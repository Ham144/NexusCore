import httpx
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app import staff_store


def test_staff_login_uses_postgres_not_midcsi(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("JWT_SECRET_REFRESH", "test-refresh")
    get_settings.cache_clear()

    def fake_ldap(username, password, settings):
        assert password == "secret"
        return {
            "username": username,
            "displayName": "Staf",
            "description": "IT",
            "mail": "staf@example",
            "office": "HQ",
        }

    monkeypatch.setattr("app.staff_door.ldap_profile", fake_ldap)
    client = TestClient(app)
    orgs = client.get("/api/org/getAllOrg")
    assert orgs.status_code == 200
    assert orgs.json()["data"][0]["_id"] == "nexus"
    denied = client.post(
        "/api/auth/login/ldap",
        json={"username": "andi", "password": "secret", "selectedOrg": "midcsi-org"},
    )
    assert denied.status_code == 400

    def no_description(username, password, settings):
        return {
            "username": username,
            "displayName": username,
            "description": "",
            "mail": "",
            "office": "",
        }

    monkeypatch.setattr("app.staff_door.ldap_profile", no_description)
    missing = client.post(
        "/api/auth/login/ldap",
        json={"username": "andi", "password": "secret", "selectedOrg": "nexus"},
    )
    assert missing.status_code == 400
    monkeypatch.setattr("app.staff_door.ldap_profile", fake_ldap)
    ok = client.post(
        "/api/auth/login/ldap",
        json={"username": "andi", "password": "secret", "selectedOrg": "nexus"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["data"]["description"] == "IT"
    me = client.get("/api/auth/getUserInfo", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["userInfo"]["username"] == "andi"
    assert staff_store.staff_by_id(body["data"]["_id"])["username"] == "andi"
    headers = {"Authorization": f"Bearer {body['access_token']}"}

    async def fake_deps(settings):
        return {"ok": True, "apps": [{"id": "midcsi", "status": "down"}]}

    monkeypatch.setattr("app.staff_door.collect_deps", fake_deps)
    note = client.post(
        "/api/v1/agent/feedback",
        headers=headers,
        json={"question": "stok kipas", "reply": "tidak tahu", "note": "salah"},
    )
    assert note.status_code == 201
    listed = client.get("/api/v1/agent/admin/feedback", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"][0]["question"] == "stok kipas"
    saved = client.put(
        "/api/v1/agent/admin/tenant",
        headers=headers,
        json={"llm": {"baseUrl": "https://example.test/v1", "model": "qwen-test"}},
    )
    assert saved.status_code == 200
    assert saved.json()["data"]["llm"]["model"] == "qwen-test"
    assert "apiKey" not in saved.json()["data"]["llm"]

    called = {}

    class FakeResponse:
        status_code = 201
        def json(self):
            return {"DocumentNo": "SO-1", "return_value": "ok"}

    class FakeClient:
        def __init__(self, timeout):
            called["timeout"] = timeout
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def post(self, url, json, headers):
            called["url"] = url
            called["body"] = json
            called["auth"] = headers.get("Authorization", "")
            return FakeResponse()

    monkeypatch.setattr("app.staff_door.httpx.AsyncClient", FakeClient)
    sent = client.post(
        "/api/v1/salesOrder/new",
        headers=headers,
        json={"customer": "C1", "products": [], "requestDeliveryDate": "2026-12-31"},
    )
    assert sent.status_code == 201
    assert sent.json()["DocumentNo"] == "SO-1"
    assert called["url"].endswith("/api/v1/salesOrder/new")
    assert called["auth"].startswith("Bearer ")

    class DownClient:
        def __init__(self, timeout):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def post(self, url, json, headers):
            raise httpx.ConnectError("down")

    monkeypatch.setattr("app.staff_door.httpx.AsyncClient", DownClient)
    down = client.post(
        "/api/v1/salesOrder/new",
        headers=headers,
        json={"customer": "C1", "products": []},
    )
    assert down.status_code == 502
    assert "MIDCSI" in down.json()["message"]

    async def fake_recap(settings, start, until, apps):
        assert start == "2026-11-01"
        assert apps == ["invoice CSI"]
        return b"PK\x03\x04excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "rekap-penggunaan.xlsx"

    monkeypatch.setattr("app.staff_door.download_recap", fake_recap)
    sid = staff_store.save_session(body["data"]["_id"], None, "rekap", "pas", [
        {"role": "user", "content": "rekap invoice CSI"},
        {"role": "assistant", "content": "Form rekap ada di kartu."},
    ])
    recap = client.post(
        "/api/v1/app-forms/recap",
        headers=headers,
        json={"from": "2026-11-01", "until": "2026-11-30", "apps": ["invoice CSI"], "sessionId": sid},
    )
    assert recap.status_code == 200
    payload = recap.json()
    assert payload["ok"] is True
    assert payload["filename"] == "rekap-penggunaan.xlsx"
    assert "sudah siap" in payload["message"]
    assert payload["action"]["kind"] == "usage_recap_ready"
    stored = client.get(f"/api/v1/agent/sessions/{sid}", headers=headers).json()["messages"]
    assert stored[-1]["role"] == "assistant"
    assert stored[-1]["action"]["downloadId"] == payload["downloadId"]
    file_res = client.get(f"/api/v1/app-forms/recap/{payload['downloadId']}", headers=headers)
    assert file_res.status_code == 200
    assert file_res.content.startswith(b"PK")
    assert "rekap-penggunaan.xlsx" in file_res.headers.get("content-disposition", "")
    missing = client.get("/api/v1/app-forms/recap/" + ("a" * 32), headers=headers)
    assert missing.status_code == 404
    bad = client.post(
        "/api/v1/app-forms/recap",
        headers=headers,
        json={"from": "2026-11-01", "until": "2026-11-30", "apps": []},
    )
    assert bad.status_code == 400
