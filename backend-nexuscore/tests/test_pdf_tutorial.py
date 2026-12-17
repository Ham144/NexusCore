from io import BytesIO

import pymupdf
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.guardrails import append_tutorial_pages, wrap_tool_result
from app import knowledge_store
from app.knowledge_store import UPLOADS, draft_from_upload
from app.main import app
from app.orchestrator import run_turn
from app.pdf_tutorial import finder_text
from app.retrieve import retrieve
from app.schemas import ToolSpec, TurnRequest
from app.tools_client import knowledge_from_retrieve


def _pdf_bytes(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((48, 72), text)
    raw = doc.tobytes()
    doc.close()
    return raw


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


def _boom_index(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("qdrant down")

    monkeypatch.setattr("app.retrieve._indexed_retrieve", boom)


def test_pdf_import_writes_page_images_and_is_not_rejected(monkeypatch):
    client, headers = _client(monkeypatch)
    raw = _pdf_bytes(
        [
            "IK-IT-03 Purchase Order\nCover approval",
            "1. Buka Purchase Orders\n2. Klik New lalu isi vendor",
        ]
    )
    imported = client.post(
        "/api/v1/knowledge/docs/import",
        headers=headers,
        files={"file": ("IK-IT-03 NAV Purchase Order.pdf", BytesIO(raw), "application/pdf")},
    )
    assert imported.status_code == 200
    draft = imported.json()["data"]
    assert draft["sourceKind"] == "pdf-tutorial"
    assert draft["docType"] == "howto"
    assert "Purchase Orders" in draft["content"]
    assert len(draft["pageImages"]) == 2
    for row in draft["pageImages"]:
        assert row["url"].startswith("/uploads/")
        path = UPLOADS / row["url"].removeprefix("/uploads/")
        assert path.is_file()
        assert path.suffix == ".png"
    assert f"![{draft['pageImages'][0]['alt']}]({draft['pageImages'][0]['url']})" in draft["content"]
    assert f"![{draft['pageImages'][1]['alt']}]({draft['pageImages'][1]['url']})" in draft["content"]
    assert draft["sourceFile"].endswith("-source.pdf")
    assert (UPLOADS / draft["sourceFile"].removeprefix("/uploads/")).is_file()
    assert not draft.get("appId")


def test_save_without_room_stays_rejected(monkeypatch):
    client, headers = _client(monkeypatch)
    missing = client.post(
        "/api/v1/knowledge/docs",
        headers=headers,
        json={"title": "Tanpa ruang", "content": "Isi catatan knowledge yang cukup panjang."},
    )
    assert missing.status_code == 400


def test_draft_from_upload_accepts_pdf():
    draft = draft_from_upload("IK-IT-04 Transfer Order.pdf", _pdf_bytes(["Transfer Order\n1. Open Transfer Orders"]))
    assert draft["sourceKind"] == "pdf-tutorial"
    assert draft["pageImages"]
    indexed = finder_text(draft)
    assert "Transfer Orders" in indexed
    assert "/uploads/" not in indexed


def test_save_keeps_tutorial_fields_and_retrieve_returns_full_doc(monkeypatch):
    _boom_index(monkeypatch)
    knowledge_store.save_room({"id": "nav", "title": "NAV", "kind": "room"})
    draft = draft_from_upload(
        "IK-IT-03 Purchase Order.pdf",
        _pdf_bytes(["Purchase Order cover", "1. Buka Purchase Orders\n2. Release the order"]),
    )
    filler = " Langkah lanjutan. " * 80
    saved, _replaced = knowledge_store.save_doc(
        {
            **draft,
            "content": f"{draft['content']}\n\n{filler}",
            "appId": "nav",
            "appTitle": "NAV",
        }
    )
    assert saved["sourceKind"] == "pdf-tutorial"
    assert len(saved["pageImages"]) == 2
    result = retrieve(Settings(), "purchase order", top_k=5)
    assert result.data
    row = result.data[0]
    assert row.source_kind == "pdf-tutorial"
    assert len(row.text) > 1200
    assert "Release the order" in row.text
    urls = [image.url for image in row.images]
    assert urls == [page["url"] for page in saved["pageImages"]]
    assert "Jangan merangkum" in result.note


def test_two_close_tutorials_ask_which_ik(monkeypatch):
    _boom_index(monkeypatch)
    knowledge_store.save_room({"id": "nav", "title": "NAV", "kind": "room"})
    for title, body in (
        ("IK-IT-03 Purchase Order", "Cara buat order NAV. Buka Purchase Orders. Isi vendor."),
        ("IK-IT-04 Transfer Order", "Cara buat order NAV. Buka Transfer Orders. Pilih lokasi."),
    ):
        knowledge_store.save_doc(
            {
                "title": title,
                "content": f"{body}\n\n![halaman 1](/uploads/{title.split()[0]}-p1.png)",
                "appId": "nav",
                "appTitle": "NAV",
                "sourceKind": "pdf-tutorial",
                "pageImages": [{"page": 1, "url": f"/uploads/{title.split()[0]}-p1.png", "alt": title}],
            }
        )
    result = retrieve(Settings(), "cara buat order NAV", top_k=5)
    payload = knowledge_from_retrieve(result, "cara buat order NAV")
    assert payload["tutorialAmbiguous"] is True
    assert payload["ambiguous"] is True
    slugs = {row["slug"] for row in payload["data"]}
    assert len(slugs) == 2
    assert "pilih" in payload["note"].lower()


def test_unique_tutorial_returns_one_ik(monkeypatch):
    _boom_index(monkeypatch)
    knowledge_store.save_room({"id": "nav", "title": "NAV", "kind": "room"})
    knowledge_store.save_doc(
        {
            "title": "IK-IT-03 Purchase Order",
            "content": "Cara buat purchase order NAV.\n1. Buka Purchase Orders.\n![p1](/uploads/po-1.png)\n![p2](/uploads/po-2.png)",
            "appId": "nav",
            "sourceKind": "pdf-tutorial",
            "pageImages": [
                {"page": 1, "url": "/uploads/po-1.png"},
                {"page": 2, "url": "/uploads/po-2.png"},
            ],
        }
    )
    knowledge_store.save_doc(
        {
            "title": "IK-IT-04 Transfer Order",
            "content": "Cara buat transfer order NAV.\n1. Buka Transfer Orders.\n![p1](/uploads/to-1.png)",
            "appId": "nav",
            "sourceKind": "pdf-tutorial",
            "pageImages": [{"page": 1, "url": "/uploads/to-1.png"}],
        }
    )
    result = retrieve(Settings(), "cara buat purchase order NAV", top_k=5)
    payload = knowledge_from_retrieve(result, "cara buat purchase order NAV")
    assert payload["tutorialAmbiguous"] is False
    assert len(payload["data"]) == 1
    assert "Purchase Order" in payload["data"][0]["title"]
    assert [image["url"] for image in payload["data"][0]["images"]] == ["/uploads/po-1.png", "/uploads/po-2.png"]


def test_email_lookup_still_returns_matching_row(monkeypatch):
    _boom_index(monkeypatch)
    knowledge_store.save_room({"id": "it", "title": "IT", "kind": "room"})
    knowledge_store.save_doc(
        {
            "title": "Email staf",
            "content": "nama,email,npwp\nPutra,putra_as@indo.net.id,01.234.567.8-901.000",
            "appId": "it",
            "appTitle": "IT",
        }
    )
    knowledge_store.save_doc(
        {
            "title": "IK-IT-03 Purchase Order",
            "content": "Cara buat purchase order.\n![p1](/uploads/po-1.png)",
            "appId": "it",
            "sourceKind": "pdf-tutorial",
            "pageImages": [{"page": 1, "url": "/uploads/po-1.png"}],
        }
    )
    result = retrieve(Settings(), "putra_as@indo.net.id", top_k=5)
    assert result.data
    assert result.data[0].title == "Email staf"
    assert "putra_as@indo.net.id" in result.data[0].text
    assert result.data[0].source_kind != "pdf-tutorial"


def test_tutorial_tool_payload_is_not_clipped_to_8000():
    long_text = ("Langkah lengkap purchase order. " * 400) + "\n![p1](/uploads/po-1.png)\n![p2](/uploads/po-2.png)"
    wrapped = wrap_tool_result(
        "search_knowledge",
        {
            "data": [
                {
                    "slug": "howto-po",
                    "title": "IK-IT-03",
                    "sourceKind": "pdf-tutorial",
                    "text": long_text,
                    "images": [
                        {"alt": "p1", "url": "/uploads/po-1.png"},
                        {"alt": "p2", "url": "/uploads/po-2.png"},
                    ],
                }
            ],
            "ambiguous": False,
        },
    )
    assert len(long_text) > 8000
    assert "/uploads/po-2.png" in wrapped
    assert wrapped.count("Langkah lengkap purchase order.") == long_text.count("Langkah lengkap purchase order.")
    assert len(wrapped) > 8000


def test_append_tutorial_pages_restores_missing_images():
    payload = {
        "ambiguous": False,
        "tutorialAmbiguous": False,
        "data": [
            {
                "slug": "howto-po",
                "sourceKind": "pdf-tutorial",
                "title": "IK-IT-03",
                "text": "Langkah",
                "images": [
                    {"alt": "halaman 1", "url": "/uploads/po-1.png"},
                    {"alt": "halaman 2", "url": "/uploads/po-2.png"},
                ],
            }
        ],
    }
    out = append_tutorial_pages("Ringkas: buat PO di NAV.", payload)
    assert "![halaman 1](/uploads/po-1.png)" in out
    assert "![halaman 2](/uploads/po-2.png)" in out


async def test_final_reply_contains_every_page_url_when_model_omits_them():
    pages = [
        {"alt": "IK-IT-03 halaman 1", "url": "/uploads/ik-it-03-p1.png"},
        {"alt": "IK-IT-03 halaman 2", "url": "/uploads/ik-it-03-p2.png"},
    ]

    async def complete(**kwargs):
        blob = " ".join(str(msg.get("content") or "") for msg in kwargs["messages"])
        assert "Jangan merangkum tutorial" in blob
        return {
            "content": "Buat purchase order di NAV sesuai IK.",
            "toolCalls": [],
            "usage": {"total_tokens": 2},
            "model": "test",
        }

    async def fake_remote(name, args, **kwargs):
        assert name == "search_knowledge"
        return {
            "payload": {
                "mode": "vector",
                "ambiguous": False,
                "tutorialAmbiguous": False,
                "data": [
                    {
                        "slug": "howto-ik-it-03",
                        "title": "IK-IT-03 Purchase Order",
                        "sourceKind": "pdf-tutorial",
                        "text": "1. Buka Purchase Orders\n2. Klik New",
                        "images": pages,
                    }
                ],
                "note": "Satu IK tutorial cocok.",
            },
            "handoff": False,
        }

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        result = await run_turn(
            TurnRequest(
                message="cara buat purchase order NAV",
                system_prompt="copilot staf",
                tools=[ToolSpec(name="search_knowledge", description="knowledge")],
            ),
            Settings(llm_api_key="x"),
            complete=complete,
        )
    finally:
        orch.dispatch_tool = orig
    assert "/uploads/ik-it-03-p1.png" in result.reply
    assert "/uploads/ik-it-03-p2.png" in result.reply
    assert "![IK-IT-03 halaman 1](/uploads/ik-it-03-p1.png)" in result.reply
    assert "![IK-IT-03 halaman 2](/uploads/ik-it-03-p2.png)" in result.reply
