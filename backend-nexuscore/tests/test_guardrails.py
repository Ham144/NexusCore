from app.retrieve import markdown_images
from app.tools_client import knowledge_rooms
from app.guardrails import (
    capability_reply,
    catalog_prefetch,
    is_self_capability_question,
    knowledge_prefetch,
    looks_like_tool_markup,
    present_reply,
    sales_order_lookup,
    synthesize_reply_from_tools,
    wrap_tool_result,
)


def test_wrap_marks_untrusted():
    wrapped = wrap_tool_result("search_products", {"observedAt": "x", "No": "A"})
    assert "DATA TIDAK TEPERCAYA" in wrapped
    assert "observedAt" not in wrapped
    assert "A" in wrapped


def test_present_reply_strips_timestamps():
    assert "2026" not in present_reply("Ada stok. 2026-11-12T02:00:00.000Z")


def test_present_reply_strips_medical_team():
    raw = (
        "Saya tidak memiliki informasi tentang efek samping medis. "
        "Untuk informasi mengenai produk CSI yang berhubungan dengan kesehatan, "
        "Anda dapat menghubungi bagian customer service atau tim medis kami."
    )
    shown = present_reply(raw)
    assert "tim medis" not in shown.lower()
    assert "tidak memiliki informasi" in shown.lower()


def test_present_reply_drops_tool_markup():
    raw = '<|DSML|function_calls><|DSML|invoke name="product_info">'
    assert looks_like_tool_markup(raw)
    assert present_reply(raw) == ""


def test_synthesize_reply_from_tools():
    messages = [
        {
            "role": "tool",
            "toolName": "search_products",
            "content": wrap_tool_result(
                "search_products",
                {"data": [{"No": "BF08A", "Description": "Kipas", "Unit_Price": 1}], "message": "ok"},
            ),
        }
    ]
    out = synthesize_reply_from_tools(messages)
    assert "BF08A" in out
    assert "Kipas" in out


def test_sales_order_lookup():
    assert sales_order_lookup("invoice CSI-2026-00110")["query"] == "CSI-2026-00110"
    assert sales_order_lookup("status NAV SO/SMD-25/08-00027")["liveStatus"] is True
    assert sales_order_lookup("halo") is None


def test_self_capability_question():
    assert is_self_capability_question("fitur apa yang kau punya")
    assert is_self_capability_question("kamu bisa apa")
    assert not is_self_capability_question("apa fitur invoice RIL")
    out = capability_reply([{"name": "search_knowledge", "description": "cari SOP."}])
    assert "search_knowledge" in out
    assert "CSI BOT" in out
    assert "NexusCore" not in out


def test_knowledge_prefetch_email_beats_customer_vocab():
    hit = knowledge_prefetch("customer putra_as@indo.net.id itu npwp nya apa ?")
    assert hit == {"q": "putra_as@indo.net.id"}
    assert knowledge_prefetch("customer C110 di Jakarta") is None
    assert knowledge_prefetch("Printer E0290 acquisition_date")["q"]
    assert knowledge_prefetch("intruksi kerja Penilaian Supplier gimana")["q"]
    assert knowledge_prefetch("cara buat purchase order NAV")["q"]
    assert knowledge_prefetch("cara buat order NAV")["q"]
    assert knowledge_prefetch("stok kipas") is None
    assert catalog_prefetch("bukti scan aplikasi apaan?")["query"].startswith("bukti scan")
    assert catalog_prefetch("kirim faktur pajak CSI")["query"].startswith("kirim faktur")
    assert catalog_prefetch("rekap penggunaan aplikasi invoice")["query"].startswith("rekap penggunaan")
    assert catalog_prefetch("siapa memakai invoice CSI")["query"].startswith("siapa memakai")
    assert catalog_prefetch("email blast faktur")["query"].startswith("email blast")
    assert catalog_prefetch("saya mau tau frekuensi usage aplikasi")["query"].startswith("saya mau tau")
    assert catalog_prefetch("stok kipas") is None


def test_empty_knowledge_is_a_miss_and_stock_stays_on_nav():
    from app.guardrails import (
        claims_empty,
        knowledge_payload_empty,
        nav_live_product_question,
        redirect_live_nav,
    )
    from app.staff_door import STAFF_PROMPT

    assert knowledge_payload_empty({"mode": "empty", "data": []})
    assert not knowledge_payload_empty({"mode": "vector", "data": [{"slug": "sop"}]})
    assert nav_live_product_question("stok kipas di mangga dua")
    assert nav_live_product_question("harga BF08A")
    assert not nav_live_product_question("rata-rata harga produk")
    assert not nav_live_product_question("berapa banyak produk stok 0")
    assert redirect_live_nav("stok kipas", {"collection": "products"})[0] == "search_products"
    assert redirect_live_nav("rata-rata harga produk", {"collection": "products"}) is None
    assert claims_empty("Data tidak ditemukan.")
    for phrase in ("search_knowledge", "search_products", "midcsi_data_query", "customer_lookup", "recommend_apps"):
        assert phrase in STAFF_PROMPT
    assert "Jangan pakai midcsi_data_query untuk stok atau harga live." in STAFF_PROMPT
    assert "TaxSync" in STAFF_PROMPT
    assert "TaxSync RIL" in STAFF_PROMPT
    assert "rekap penggunaan aplikasi" in STAFF_PROMPT.lower()
    assert "editor n8n" in STAFF_PROMPT
    assert "Laporkan ke IT" in STAFF_PROMPT
    assert "sedang tidak tersedia" in STAFF_PROMPT
    from app.registry import get_tool

    customer = get_tool("customer_lookup")
    sales = get_tool("sales_orders")
    assert customer and "TaxSync" in customer[1].description
    assert sales and "Rekap penggunaan aplikasi" in sales[1].description


def test_knowledge_rooms_marks_close_matches_ambiguous():
    ambiguous, rooms = knowledge_rooms(
        [
            {"appId": "invoice-ril", "appTitle": "invoice RIL", "title": "IK RIL", "score": 0.81},
            {"appId": "invoice-csi", "appTitle": "invoice CSI", "title": "IK CSI", "score": 0.77},
        ]
    )
    assert ambiguous is True
    assert len(rooms) == 2
    far, _ = knowledge_rooms(
        [
            {"appId": "invoice-ril", "title": "IK RIL", "score": 0.9},
            {"appId": "midcsi", "title": "lain", "score": 0.2},
        ]
    )
    assert far is False


def test_markdown_images_from_tutorial_chunk():
    rows = markdown_images("Klik New.\n![Menu Items](/uploads/ik-items.png)\nLalu OK.")
    assert rows == [{"alt": "Menu Items", "url": "/uploads/ik-items.png"}]
