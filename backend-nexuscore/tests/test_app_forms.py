from urllib.parse import quote
import json

from app.app_forms import (
    _zip_recap_files,
    feature_form_from_turn,
    file_from_completion_html,
    load_recap_file,
    parse_recap_request,
    recap_fail_message,
    recap_ready_message,
    save_recap_file,
    selected_recap_apps,
)
from app.guardrails import action_from_messages, catalog_prefetch


def test_recap_form_attaches_for_usage_question():
    action = action_from_messages([{"role": "user", "content": "saya mau tau frekuensi usage aplikasi"}])
    assert action["kind"] == "usage_recap_form"
    assert action["selected"]
    assert catalog_prefetch("saya mau tau frekuensi usage aplikasi")


def test_taxsync_form_attaches_for_faktur():
    action = feature_form_from_turn([{"role": "user", "content": "kirim faktur pajak CSI"}])
    assert action["kind"] == "taxsync_form"
    assert action["company"] == "CSI"


def test_sales_order_action_wins_over_feature_form():
    messages = [
        {"role": "user", "content": "buat sales order"},
        {
            "role": "tool",
            "toolName": "propose_sales_order",
            "content": 'TOOL_RESULT propose_sales_order\n{"kind":"sales_order_draft","ready":true,"customer":{"No":"C1"}}',
        },
    ]
    action = action_from_messages(messages)
    assert action["kind"] == "sales_order_draft"


def test_recap_request_requires_dates_and_apps():
    start, until, apps = parse_recap_request(
        {"from": "2026-11-01", "until": "2026-11-30", "apps": ["invoice CSI"]}
    )
    assert start == "2026-11-01"
    assert until == "2026-11-30"
    assert apps == ["invoice CSI"]
    try:
        parse_recap_request({"from": "kemarin", "until": "2026-11-30", "apps": ["invoice CSI"]})
        raise AssertionError("tanggal invalid harus ditolak")
    except ValueError:
        pass


def test_selected_recap_apps_follows_query():
    assert selected_recap_apps("siapa memakai invoice CSI") == ["invoice CSI"]
    assert "E form CSI" in selected_recap_apps("rekap e-form")


def test_completion_html_yields_binary_file():
    payload = [{"data": {"type": "Buffer", "data": [80, 75, 3, 4]}, "fileName": "rekap.csv", "type": "text/csv"}]
    html = f'JSON.parse(decodeURIComponent("{quote(json.dumps(payload))}"))'
    extracted = file_from_completion_html(html)
    assert extracted is not None
    content, mime, name = extracted
    assert content.startswith(b"PK")
    assert mime == "text/csv"
    assert name == "rekap.csv"


def test_zip_recap_files_keeps_unique_names():
    import io
    import zipfile

    packed = _zip_recap_files([("a.csv", b"one"), ("a.csv", b"two")])
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        assert archive.namelist() == ["a.csv", "1-a.csv"]
        assert archive.read("a.csv") == b"one"
        assert archive.read("1-a.csv") == b"two"


def test_recap_ready_message_names_range_and_apps():
    text = recap_ready_message("2026-11-01", "2026-11-30", ["invoice CSI", "Invoice RIL"], "rekap-penggunaan.zip")
    assert "sudah siap" in text
    assert "2026-11-01" in text
    assert "invoice CSI" in text
    assert "invoice RIL" in text
    assert "rekap-penggunaan.zip" in text
    assert "Unduh file" in text
    assert "gagal disiapkan" in recap_fail_message("Rekap tidak tersedia")


def test_recap_file_store_is_staff_scoped(tmp_path, monkeypatch):
    monkeypatch.setattr("app.app_forms.RECAP_STORE", tmp_path)
    token = save_recap_file("7", b"PK\x03\x04excel", "application/zip", "rekap-penggunaan.zip")
    content, mime, name = load_recap_file("7", token)
    assert content.startswith(b"PK")
    assert mime == "application/zip"
    assert name == "rekap-penggunaan.zip"
    try:
        load_recap_file("8", token)
        raise AssertionError("staf lain tidak boleh membuka file rekap")
    except ValueError:
        pass
