from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def _client(monkeypatch, description="IT"):
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("JWT_SECRET_REFRESH", "test-refresh")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.staff_door.ldap_profile",
        lambda username, password, settings: {
            "username": username,
            "displayName": "Staf",
            "description": description,
            "mail": "",
            "office": "",
        },
    )
    monkeypatch.setattr("app.knowledge_api.index_doc", lambda settings, doc: None)
    client = TestClient(app)
    login = client.post(
        "/api/auth/login/ldap",
        json={"username": "andi", "password": "secret", "selectedOrg": "nexus"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    return client, {"Authorization": f"Bearer {token}"}


def test_knowledge_saved_in_postgres_without_hub(monkeypatch):
    client, headers = _client(monkeypatch)
    room = client.post(
        "/api/v1/catalog/apps",
        headers=headers,
        json={"title": "SOP gudang", "kind": "room"},
    )
    assert room.status_code == 201
    room_id = room.json()["data"]["id"]
    created = client.post(
        "/api/v1/knowledge/docs",
        headers=headers,
        json={
            "title": "Cek stok",
            "content": "Langkah satu: buka lokasi.",
            "appId": room_id,
            "appTitle": "SOP gudang",
            "docType": "howto",
        },
    )
    assert created.status_code == 201
    assert created.json()["data"]["appId"] == room_id
    listed = client.get("/api/v1/knowledge/docs", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"][0]["title"] == "Cek stok"
    catalog = client.get("/api/v1/catalog/apps", headers=headers)
    assert catalog.status_code == 200
    assert any(row["id"] == room_id for row in catalog.json()["data"])


def test_catalog_and_knowledge_require_staff_session(monkeypatch):
    client, _headers = _client(monkeypatch)
    client.cookies.clear()
    assert client.get("/api/v1/catalog/apps").status_code == 401
    assert client.get("/api/v1/catalog/links").status_code == 401
    assert client.get("/api/v1/knowledge/docs").status_code == 401
    assert client.get("/api/v1/knowledge/search?q=sop").status_code == 401


def test_update_app_keeps_catalog_ranking_fields(monkeypatch):
    client, headers = _client(monkeypatch)
    created = client.post(
        "/api/v1/catalog/apps",
        headers=headers,
        json={
            "id": "invoice-ril",
            "title": "invoice RIL",
            "url": "http://192.168.169.8",
            "capabilities": ["scan invoice RIL"],
            "useCases": ["mencatat barang masuk"],
            "audiences": ["gudang"],
        },
    )
    assert created.status_code == 201
    updated = client.put(
        "/api/v1/catalog/apps/invoice-ril",
        headers=headers,
        json={"title": "invoice RIL", "url": "http://192.168.169.8", "description": "Scan Invoice RIL"},
    )
    assert updated.status_code == 200
    room = updated.json()["data"]
    assert room["capabilities"] == ["scan invoice RIL"]
    assert room["useCases"] == ["mencatat barang masuk"]
    assert room["audiences"] == ["gudang"]


def test_knowledge_save_requires_active_room(monkeypatch):
    client, headers = _client(monkeypatch)
    missing = client.post(
        "/api/v1/knowledge/docs",
        headers=headers,
        json={"title": "Tanpa ruang", "content": "Isi catatan."},
    )
    assert missing.status_code == 400
    unknown = client.post(
        "/api/v1/knowledge/docs",
        headers=headers,
        json={"title": "Ruang salah", "content": "Isi catatan.", "appId": "tidak-ada"},
    )
    assert unknown.status_code == 400


def test_non_it_cannot_write_knowledge(monkeypatch):
    client, headers = _client(monkeypatch, description="sales")
    res = client.post(
        "/api/v1/knowledge/docs",
        headers=headers,
        json={"title": "X", "content": "isi"},
    )
    assert res.status_code == 403
