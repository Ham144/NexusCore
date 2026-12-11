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
        "/api/v1/hub/apps",
        headers=headers,
        json={"title": "SOP gudang", "kind": "room"},
    )
    assert room.status_code == 201
    room_id = room.json()["data"]["id"]
    created = client.post(
        "/api/v1/hub/docs",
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
    listed = client.get("/api/v1/hub/docs")
    assert listed.status_code == 200
    assert listed.json()["data"][0]["title"] == "Cek stok"


def test_non_it_cannot_write_knowledge(monkeypatch):
    client, headers = _client(monkeypatch, description="sales")
    res = client.post(
        "/api/v1/hub/docs",
        headers=headers,
        json={"title": "X", "content": "isi"},
    )
    assert res.status_code == 403
