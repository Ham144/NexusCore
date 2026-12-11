from app.config import Settings
from app import knowledge_store
from app.retrieve import retrieve


def test_retrieve_uses_postgres_when_index_is_down(monkeypatch):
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
