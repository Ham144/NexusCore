from fastapi.testclient import TestClient

from app.config import get_settings
from app.deps import collect_catalog_links, probe_form, reset_deps_cache
from app.knowledge_store import delete_doc, delete_room, list_docs, list_rooms, save_room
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
    client = TestClient(app)
    login = client.post(
        "/api/auth/login/ldap",
        json={"username": "andi", "password": "secret", "selectedOrg": "nexus"},
    )
    assert login.status_code == 200
    return client, {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_probe_form_is_down_when_any_url_fails():
    reset_deps_cache()

    async def fake_get(url, **_kwargs):
        if url.endswith("/ril"):
            return 503, "down"
        return 200, "<html>ok</html>"

    recap = await probe_form("n8n-penggunaan-app", ["http://form.test/rekap"], get_settings(), fake_get)
    assert recap["status"] == "ok"
    tax = await probe_form(
        "n8n-email-formater",
        ["http://form.test/csi", "http://form.test/ril"],
        get_settings(),
        fake_get,
    )
    assert tax["status"] == "down"


async def test_catalog_links_are_public_statuses_only(monkeypatch):
    reset_deps_cache()

    async def fake_deps(settings, **_kwargs):
        return {
            "qdrant": {"status": "ok", "detail": "ok:11"},
            "llm": {"status": "ok", "url": "http://secret-llm/models"},
            "apps": [
                {"id": "midcsi", "enabled": True, "status": "ok", "http": 200, "url": "http://192.168.169.3:7047/api/v1/apps/midcsi/tools"},
                {"id": "petty-cash", "enabled": True, "status": "down", "detail": "timeout", "url": "http://192.168.169.20/api"},
                {"id": "s-bit", "enabled": False, "status": "not_wired"},
            ],
            "forms": [
                {"id": "n8n-penggunaan-app", "kind": "form", "status": "ok"},
                {"id": "n8n-email-formater", "kind": "form", "status": "down", "detail": "timeout"},
            ],
        }

    monkeypatch.setattr("app.deps.collect_deps", fake_deps)
    payload = await collect_catalog_links(get_settings())
    dumped = str(payload)
    assert "/api/v1/apps/" not in dumped
    assert "secret-llm" not in dumped
    assert "timeout" not in dumped
    assert '"http"' not in dumped
    assert payload["system"]["qdrant"] == "live"
    assert payload["system"]["llm"] == "live"
    midcsi = next(row for row in payload["items"] if row["id"] == "midcsi")
    assert "RAG" in midcsi["tags"] and "API" in midcsi["tags"]
    assert midcsi["api"] == "live"
    sbit = next(row for row in payload["items"] if row["id"] == "s-bit")
    assert sbit["api"] == "catalog"
    recap = next(row for row in payload["items"] if row["id"] == "n8n-penggunaan-app")
    assert "Form" in recap["tags"]
    assert recap["form"] == "live"
    assert recap["live"] is True
    tax = next(row for row in payload["items"] if row["id"] == "n8n-email-formater")
    assert tax["form"] == "down"
    assert tax["live"] is False
    assert payload["local"][0]["id"] == "recommend_apps"
    room = save_room({"title": "SOP gudang uji", "kind": "room", "id": "sop-gudang-uji"})
    payload = await collect_catalog_links(get_settings())
    knowledge_room = next(row for row in payload["items"] if row["id"] == room["id"])
    assert knowledge_room["kind"] == "room"
    assert "RAG" in knowledge_room["tags"]
    assert "API" not in knowledge_room["tags"]
    assert knowledge_room["url"] == ""


def test_catalog_links_require_staff_session(monkeypatch):
    client, _headers = _client(monkeypatch)
    client.cookies.clear()
    assert client.get("/api/v1/catalog/links").status_code == 401


def test_deleted_seed_room_does_not_return(monkeypatch):
    from app.catalog import recommend_apps

    list_rooms()
    for doc in list_docs("bukti-scan"):
        delete_doc(str(doc.get("_id") or ""))
    assert delete_room("bukti-scan")
    rooms = list_rooms()
    assert all(room["id"] != "bukti-scan" for room in rooms)
    payload = recommend_apps({"query": "bukti scan aplikasi apaan?", "limit": 5})
    ids = [row["id"] for row in payload["data"]["apps"]]
    assert "bukti-scan" not in ids


def test_delete_room_refuses_when_docs_remain():
    list_rooms()
    try:
        delete_room("bukti-scan")
        raised = False
    except ValueError as exc:
        raised = True
        assert "dokumen" in str(exc).lower()
    assert raised
    assert any(room["id"] == "bukti-scan" for room in list_rooms())


def test_room_without_url_saves_as_knowledge_room():
    room = save_room({"title": "SOP gudang", "kind": "room"})
    assert room["kind"] == "room"
    assert room["url"] == ""
    listed = list_rooms()
    assert any(item["id"] == room["id"] and item["kind"] == "room" for item in listed)
