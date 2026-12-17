from app.config import Settings
from app import knowledge_store
from app.retrieve import retrieve


def test_retrieve_uses_postgres_when_index_is_down(monkeypatch):
    knowledge_store.save_room({"id": "sales", "title": "Sales", "kind": "room"})
    knowledge_store.save_doc(
        {
            "title": "Cara retur kipas",
            "content": "Langkah retur kipas: cek nomor seri lalu buat tiket.",
            "appId": "sales",
            "appTitle": "Sales",
        }
    )

    def boom(*_args, **_kwargs):
        raise RuntimeError("qdrant down")

    monkeypatch.setattr("app.retrieve._indexed_retrieve", boom)
    result = retrieve(Settings(), "retur kipas", top_k=3)
    assert result.mode == "text"
    assert result.data[0].title == "Cara retur kipas"
    assert "tiket" in result.data[0].text


def test_retrieve_ignores_deleted_and_inactive_rooms(monkeypatch):
    knowledge_store.save_room({"id": "sales", "title": "Sales", "kind": "room"})
    knowledge_store.save_doc(
        {
            "title": "Cara retur kipas",
            "content": "Langkah retur kipas: cek nomor seri lalu buat tiket.",
            "appId": "sales",
            "appTitle": "Sales",
        }
    )
    monkeypatch.setattr("app.retrieve._indexed_retrieve", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("qdrant down")))
    for doc in knowledge_store.list_docs("sales"):
        knowledge_store.delete_doc(str(doc.get("_id") or ""))
    assert knowledge_store.delete_room("sales")
    gone = retrieve(Settings(), "retur kipas", top_k=3)
    assert all(row.app_id != "sales" for row in gone.data)
    locked = retrieve(Settings(), "retur kipas", top_k=3, app_id="sales")
    assert locked.mode == "empty"
    assert locked.data == []

    knowledge_store.save_room({"id": "arsip", "title": "Arsip", "kind": "room"})
    knowledge_store.save_doc(
        {
            "title": "Catatan arsip kipas",
            "content": "Langkah retur kipas di gudang arsip.",
            "appId": "arsip",
            "appTitle": "Arsip",
        }
    )
    knowledge_store.save_room({"id": "arsip", "title": "Arsip", "kind": "room", "active": False})
    hidden = retrieve(Settings(), "retur kipas", top_k=5)
    assert all(row.app_id != "arsip" for row in hidden.data)
