from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import connect
from app.main import app
from app.usage import record_usage, usage_dashboard
from app import staff_store


def _client(monkeypatch, description="IT", username="andi"):
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("JWT_SECRET_REFRESH", "test-refresh")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.staff_door.ldap_profile",
        lambda username_in, password, settings: {
            "username": username_in,
            "displayName": username_in,
            "description": description,
            "mail": "",
            "office": "",
        },
    )
    client = TestClient(app)
    login = client.post(
        "/api/auth/login/ldap",
        json={"username": username, "password": "secret", "selectedOrg": "nexus"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    staff = login.json()["data"]
    return client, {"Authorization": f"Bearer {token}"}, staff


def test_usage_requires_staff_session(monkeypatch):
    client, _headers, _staff = _client(monkeypatch)
    client.cookies.clear()
    assert client.get("/api/v1/agent/usage").status_code == 401


def test_usage_dashboard_counts_turns_tokens_and_delta(monkeypatch):
    client, headers, staff = _client(monkeypatch)
    now = datetime.now(timezone.utc)
    record_usage(
        staff=staff,
        session_id="1",
        kind="chat",
        model="qwen-test",
        model_mode="pas",
        prompt_tokens=80,
        completion_tokens=20,
        total_tokens=100,
        tools=["recommend_apps", "search_knowledge"],
        latency_ms=400,
    )
    record_usage(
        staff=staff,
        session_id="1",
        kind="knowledge_search",
        model="text-embedding-v3",
        latency_ms=50,
    )
    with connect() as conn:
        conn.execute(
            "update ai_usage set created_at = %s where kind = 'chat'",
            (now - timedelta(days=8),),
        )
    older = usage_dashboard(staff, "7d")
    assert older["totals"]["turns"] == 0
    assert older["previous"]["turns"] == 1
    assert older["deltas"]["turns"]["direction"] == "down"

    record_usage(
        staff=staff,
        session_id="2",
        kind="chat",
        model="qwen-test",
        model_mode="pas",
        prompt_tokens=40,
        completion_tokens=10,
        total_tokens=50,
        tools=["search_knowledge"],
        latency_ms=220,
    )
    data = client.get("/api/v1/agent/usage?range=7d", headers=headers).json()["data"]
    assert data["scope"] == "all"
    assert data["totals"]["turns"] == 1
    assert data["totals"]["tokens"] == 50
    assert data["totals"]["knowledgeSearches"] == 1
    assert data["deltas"]["turns"]["direction"] == "flat"
    assert data["frequency"]["turnsPerDay"] > 0
    assert any(row["turns"] == 1 for row in data["series"])
    assert data["models"][0]["name"] == "qwen-test"
    assert data["tools"][0]["name"] == "search_knowledge"
    assert data["staff"][0]["username"] == "andi"


def test_non_it_usage_is_own_only(monkeypatch):
    it_client, it_headers, it_staff = _client(monkeypatch, description="IT", username="andi")
    sales_client, sales_headers, sales_staff = _client(monkeypatch, description="sales", username="budi")
    record_usage(staff=it_staff, kind="chat", total_tokens=10, session_id="a")
    record_usage(staff=sales_staff, kind="chat", total_tokens=20, session_id="b")
    all_view = it_client.get("/api/v1/agent/usage?range=24h", headers=it_headers).json()["data"]
    own_view = sales_client.get("/api/v1/agent/usage?range=24h", headers=sales_headers).json()["data"]
    assert all_view["totals"]["turns"] == 2
    assert all_view["scope"] == "all"
    assert own_view["scope"] == "self"
    assert own_view["totals"]["turns"] == 1
    assert own_view["totals"]["tokens"] == 20
    assert own_view["staff"] == []


def test_backfill_reads_existing_sessions(monkeypatch):
    _client(monkeypatch, username="andi")
    staff = staff_store.staff_by_id("1")
    staff_store.save_session(
        staff["_id"],
        None,
        "stok",
        "pas",
        [
            {"role": "user", "content": "stok?"},
            {"role": "assistant", "content": "ada"},
            {"role": "user", "content": "lagi?"},
            {"role": "assistant", "content": "ada"},
        ],
    )
    from app.usage import backfill_session_usage

    with connect() as conn:
        conn.execute("truncate table ai_usage")
        backfill_session_usage(conn)
        n = conn.execute("select count(*) as n from ai_usage where kind = 'chat_history'").fetchone()["n"]
    assert n == 2
