from app.catalog import rank_apps, recommend_apps


APPS = [
    {
        "id": "invoice-ril",
        "title": "invoice RIL",
        "description": "Scan Invoice RIL",
        "kind": "app",
        "capabilities": ["scan invoice RIL", "mencatat barang masuk gudang"],
        "useCases": ["memproses pergerakan barang dari invoice organisasi RIL"],
        "keywords": ["invoice ril", "gudang"],
        "audiences": ["gudang"],
        "sortOrder": 1,
    },
    {
        "id": "s-bit",
        "title": "s-bit",
        "description": "Sales Force Automation",
        "kind": "app",
        "capabilities": ["membuat sales order"],
        "useCases": ["membuat sales order untuk customer toko"],
        "keywords": ["s-bit", "buat so", "sales order"],
        "audiences": ["sales"],
        "sortOrder": 2,
    },
]


def test_rank_apps_prefers_invoice_ril_for_warehouse_intake():
    ranked = rank_apps(APPS, "mencatat barang masuk dari invoice RIL", role="gudang", limit=3)
    assert ranked[0]["app"]["id"] == "invoice-ril"


def test_recommend_apps_reads_nexuscore_catalog(monkeypatch):
    monkeypatch.setattr("app.catalog.list_rooms", lambda: [*APPS, {"id": "sop-gudang", "kind": "room", "title": "SOP gudang"}])
    payload = recommend_apps({"query": "buat sales order", "limit": 2})
    ids = [row["id"] for row in payload["data"]["apps"]]
    assert ids[0] == "s-bit"
    assert "sop-gudang" not in ids


def test_seed_reads_data_projects_and_ranks_bukti_scan():
    from app.catalog_seed import _projects, seed_catalog
    from app.catalog import recommend_apps as rec
    from app.knowledge_store import list_rooms

    rows = _projects()
    assert any(row.get("id") == "bukti-scan" for row in rows)
    seed_catalog()
    rooms = list_rooms()
    bukti = next(room for room in rooms if room["id"] == "bukti-scan")
    assert "arsip bukti scan" in (bukti.get("description") or "").lower()
    payload = rec({"query": "bukti scan aplikasi apaan?", "limit": 3})
    ids = [row["id"] for row in payload["data"]["apps"]]
    assert ids[0] == "bukti-scan"
    tax = rec({"query": "kirim faktur pajak PDF ke customer", "limit": 3})
    assert tax["data"]["apps"][0]["id"] == "n8n-email-formater"
    recap = rec({"query": "rekap penggunaan aplikasi invoice CSI", "limit": 3})
    assert recap["data"]["apps"][0]["id"] == "n8n-penggunaan-app"
    who = rec({"query": "siapa memakai invoice CSI", "limit": 3})
    assert who["data"]["apps"][0]["id"] == "n8n-penggunaan-app"
    scan = rec({"query": "scan invoice CSI barang masuk gudang", "limit": 3})
    assert scan["data"]["apps"][0]["id"] == "invoice-csi"
    tax_csi = rec({"query": "TaxSync CSI", "limit": 3})
    assert tax_csi["data"]["apps"][0]["id"] == "n8n-email-formater"
    tax_ril = rec({"query": "TaxSync RIL", "limit": 3})
    assert tax_ril["data"]["apps"][0]["id"] == "n8n-email-formater"
