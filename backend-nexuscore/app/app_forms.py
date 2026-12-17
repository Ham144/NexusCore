from __future__ import annotations

import json
import re
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from app.config import Settings

RECAP_STORE = Path(__file__).resolve().parents[1] / "data" / "recaps"
SAFE_DOWNLOAD_ID = re.compile(r"^[a-f0-9]{32}$")

RECAP_APPS = (
    {"id": "s-bit", "label": "s-bit", "value": "https://s-bit.muara.co.id/", "tokens": ("s-bit", "sbit", "s bit")},
    {"id": "midcsi", "label": "MIDCSI", "value": "http://midcsi.muara.co.id:7047/", "tokens": ("midcsi", "mid csi")},
    {"id": "e-form-csi", "label": "e-form CSI", "value": "E form CSI", "tokens": ("e-form csi", "eform csi", "e form csi")},
    {"id": "e-form-ril", "label": "e-form RIL", "value": "E form RIL", "tokens": ("e-form ril", "eform ril", "e form ril")},
    {"id": "invoice-csi", "label": "invoice CSI", "value": "invoice CSI", "tokens": ("invoice csi",)},
    {"id": "invoice-ril", "label": "invoice RIL", "value": "Invoice RIL", "tokens": ("invoice ril",)},
    {"id": "service-log", "label": "service log", "value": "Catatan Return Barang service", "tokens": ("service log", "return service", "catatan return")},
    {"id": "antrian", "label": "antrian", "value": "antrian-warehouse", "tokens": ("antrian", "antrean", "movetrace")},
)

RECAP_ASK_RE = re.compile(
    r"\b("
    r"rekap penggunaan|penggunaan aplikasi|aktivitas user|pemakaian aplikasi|"
    r"siapa memakai|recap|frekuensi|usage|frekuensi penggunaan|usage aplikasi|"
    r"unduh excel pemakaian|excel pemakaian"
    r")\b",
    re.I,
)
TAX_ASK_RE = re.compile(
    r"\b("
    r"faktur pajak|taxsync|kirim faktur|pdf faktur|blast faktur|email faktur|"
    r"customer faktur|nik faktur|gagal terkirim|zip faktur"
    r")\b",
    re.I,
)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
N8N_FORM_BASE = "http://192.168.169.3:5678"
RECAP_FORM_PATH = "/form/3767bebf-8af6-4499-a9a3-ddf53e609f21"


def _today() -> date:
    return date.today()


def default_recap_range() -> tuple[str, str]:
    until = _today()
    start = until - timedelta(days=30)
    return start.isoformat(), until.isoformat()


def recap_apps_public() -> list[dict[str, str]]:
    return [{"id": row["id"], "label": row["label"], "value": row["value"]} for row in RECAP_APPS]


def selected_recap_apps(query: str) -> list[str]:
    text = str(query or "").lower()
    picked = [row["value"] for row in RECAP_APPS if any(token in text for token in row["tokens"])]
    if "e-form" in text or "eform" in text:
        if "csi" not in text and "ril" not in text:
            picked.extend(["E form CSI", "E form RIL"])
    if "invoice" in text and "csi" not in text and "ril" not in text:
        picked.extend(["invoice CSI", "Invoice RIL"])
    unique: list[str] = []
    for value in picked:
        if value not in unique:
            unique.append(value)
    return unique or [row["value"] for row in RECAP_APPS]


def recap_form_action(query: str) -> dict[str, Any]:
    start, until = default_recap_range()
    return {
        "kind": "usage_recap_form",
        "ready": True,
        "title": "Rekap penggunaan aplikasi",
        "from": start,
        "until": until,
        "apps": recap_apps_public(),
        "selected": selected_recap_apps(query),
    }


def taxsync_form_action(query: str) -> dict[str, Any]:
    text = str(query or "").lower()
    company = "RIL" if re.search(r"\bril\b", text) and not re.search(r"\bcsi\b", text) else "CSI"
    return {
        "kind": "taxsync_form",
        "ready": True,
        "title": "TaxSync faktur pajak",
        "company": company,
    }


def last_user_text(messages: list[dict]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user":
            return str(msg.get("content") or "")
    return ""


def feature_form_from_turn(messages: list[dict]) -> dict[str, Any] | None:
    query = last_user_text(messages)
    if TAX_ASK_RE.search(query) and not RECAP_ASK_RE.search(query):
        return taxsync_form_action(query)
    if RECAP_ASK_RE.search(query):
        return recap_form_action(query)
    return None


def recap_form_url(settings: Settings) -> str:
    custom = str(getattr(settings, "n8n_recap_form_url", "") or "").strip()
    return custom or f"{N8N_FORM_BASE}{RECAP_FORM_PATH}"


def webhook_base(settings: Settings) -> str:
    custom = str(getattr(settings, "n8n_webhook_base", "") or "").strip()
    return (custom or N8N_FORM_BASE).rstrip("/")


def parse_recap_request(body: dict) -> tuple[str, str, list[str]]:
    start = str(body.get("from") or "").strip()
    until = str(body.get("until") or "").strip()
    if not DATE_RE.match(start) or not DATE_RE.match(until):
        raise ValueError("Tanggal wajib YYYY-MM-DD")
    if start > until:
        raise ValueError("Dari Tanggal tidak boleh setelah Hingga Tanggal")
    raw = body.get("apps")
    values = [str(item).strip() for item in raw] if isinstance(raw, list) else []
    allowed = {row["value"] for row in RECAP_APPS}
    apps = [item for item in values if item in allowed]
    if not apps:
        raise ValueError("Pilih minimal satu aplikasi")
    return start, until, apps


def _looks_like_file(content: bytes, content_type: str) -> bool:
    if not content or content.lstrip().startswith((b"<!DOCTYPE", b"<html", b"{", b"[")):
        return False
    kind = content_type.lower()
    if any(token in kind for token in ("spreadsheet", "excel", "octet-stream", "zip", "xlsx", "csv", "ms-excel")):
        return True
    return content.startswith((b"PK", b"\xd0\xcf\x11\xe0"))


def _bytes_from_binary_payload(payload: Any) -> bytes:
    if isinstance(payload, (bytes, bytearray)):
        return bytes(payload)
    if isinstance(payload, str):
        return payload.encode("latin-1")
    if isinstance(payload, dict) and payload.get("type") == "Buffer" and isinstance(payload.get("data"), list):
        return bytes(int(item) & 0xFF for item in payload["data"])
    if isinstance(payload, list):
        return bytes(int(item) & 0xFF for item in payload)
    return b""


def file_from_completion_html(html: str) -> tuple[bytes, str, str] | None:
    match = re.search(r'JSON\.parse\(decodeURIComponent\("([^"]*)"\)\)', html or "")
    if not match:
        return None
    raw = match.group(1)
    if not raw:
        return None
    try:
        parsed = json.loads(unquote(raw))
    except Exception:
        return None
    rows = parsed if isinstance(parsed, list) else [parsed] if isinstance(parsed, dict) else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        content = _bytes_from_binary_payload(row.get("data"))
        if not content:
            continue
        name = str(row.get("fileName") or "rekap-penggunaan.csv").replace("/", "-")
        mime = str(row.get("type") or "application/octet-stream")
        return content, mime, name
    return None


def _filename(headers: httpx.Headers, fallback: str) -> str:
    raw = headers.get("content-disposition") or ""
    match = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', raw, re.I)
    name = (match.group(1) if match else fallback).strip() or fallback
    return name.replace("/", "-")


async def _poll_form(client: httpx.AsyncClient, waiting_url: str) -> None:
    parsed = urlparse(waiting_url)
    signature = (parse_qs(parsed.query).get("signature") or [""])[0]
    status_url = waiting_url.split("?", 1)[0].rstrip("/") + "/n8n-execution-status"
    params = {"signature": signature} if signature else None
    for _ in range(90):
        response = await client.get(status_url, params=params)
        text = (response.text or "").strip()
        if text in {"success", "form-waiting"}:
            return
        if text in {"canceled", "crashed", "error", "null"}:
            raise RuntimeError("Rekap gagal dijalankan")
        await _sleep(1.1)
    raise RuntimeError("Rekap terlalu lama. Coba lagi.")


async def _sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)


async def _download_one_recap(
    client: httpx.AsyncClient, url: str, start: str, until: str, app: str
) -> tuple[bytes, str, str]:
    payload = {
        "field-0": (None, start),
        "field-1": (None, until),
        "field-2": (None, json.dumps([app], ensure_ascii=False)),
    }
    response = await client.post(url, files=payload)
    content_type = response.headers.get("content-type") or ""
    body = response.content or b""
    if response.status_code >= 400:
        raise RuntimeError("Rekap tidak tersedia")
    if _looks_like_file(body, content_type):
        return body, content_type or "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", _filename(
            response.headers, "rekap-penggunaan.xlsx"
        )
    waiting = ""
    try:
        parsed = response.json()
    except Exception:
        parsed = None
    if isinstance(parsed, dict):
        waiting = str(parsed.get("formWaitingUrl") or "").strip()
    if waiting:
        await _poll_form(client, waiting)
        follow = await client.get(waiting)
        follow_type = follow.headers.get("content-type") or ""
        follow_body = follow.content or b""
        if follow.status_code < 400 and _looks_like_file(follow_body, follow_type):
            return follow_body, follow_type or "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", _filename(
                follow.headers, "rekap-penggunaan.xlsx"
            )
        extracted = file_from_completion_html(follow.text or "")
        if extracted:
            return extracted
    raise RuntimeError("Rekap selesai, tetapi file Excel tidak kembali. Coba lagi.")


def _zip_recap_files(files: list[tuple[str, bytes]]) -> bytes:
    import io
    import zipfile

    buffer = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in files:
            unique = name or "rekap.csv"
            index = 1
            while unique in used:
                unique = f"{index}-{name}"
                index += 1
            used.add(unique)
            archive.writestr(unique, content)
    return buffer.getvalue()


async def download_recap(settings: Settings, start: str, until: str, apps: list[str]) -> tuple[bytes, str, str]:
    url = recap_form_url(settings)
    timeout = httpx.Timeout(180.0, connect=10.0)
    collected: list[tuple[str, bytes]] = []
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        for app in apps:
            content, _ctype, name = await _download_one_recap(client, url, start, until, app)
            collected.append((name, content))
    if len(collected) == 1:
        name, content = collected[0]
        mime = "text/csv" if name.lower().endswith(".csv") else "application/vnd.ms-excel"
        if content.startswith(b"PK"):
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return content, mime, name
    return _zip_recap_files(collected), "application/zip", "rekap-penggunaan.zip"


def recap_app_labels(apps: list[str]) -> list[str]:
    labels = []
    by_value = {row["value"]: row["label"] for row in RECAP_APPS}
    for value in apps:
        labels.append(by_value.get(value, value))
    return labels


def recap_ready_message(start: str, until: str, apps: list[str], filename: str) -> str:
    labels = ", ".join(recap_app_labels(apps)) or "aplikasi terpilih"
    return (
        f"Rekap penggunaan aplikasi sudah siap.\n"
        f"Rentang: {start} sampai {until}.\n"
        f"Aplikasi: {labels}.\n"
        f"File: {filename}.\n"
        "Tekan Unduh file di pesan ini jika ingin menyimpan."
    )


def recap_fail_message(reason: str) -> str:
    detail = str(reason or "").strip() or "Rekap tidak tersedia"
    return f"Rekap penggunaan aplikasi gagal disiapkan. {detail}"


def save_recap_file(staff_id: str, content: bytes, content_type: str, filename: str) -> str:
    token = uuid.uuid4().hex
    folder = RECAP_STORE / str(staff_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / token).write_bytes(content)
    (folder / f"{token}.json").write_text(
        json.dumps(
            {
                "filename": filename,
                "contentType": content_type,
                "staffId": str(staff_id),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return token


def load_recap_file(staff_id: str, download_id: str) -> tuple[bytes, str, str]:
    token = str(download_id or "").strip().lower()
    if not SAFE_DOWNLOAD_ID.match(token):
        raise ValueError("File rekap tidak ditemukan")
    folder = RECAP_STORE / str(staff_id)
    meta_path = folder / f"{token}.json"
    file_path = folder / token
    if not meta_path.is_file() or not file_path.is_file():
        raise ValueError("File rekap tidak ditemukan")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if str(meta.get("staffId") or "") != str(staff_id):
        raise ValueError("File rekap tidak ditemukan")
    filename = str(meta.get("filename") or "rekap-penggunaan.xlsx")
    content_type = str(meta.get("contentType") or "application/octet-stream")
    return file_path.read_bytes(), content_type, filename


def _company(value: str) -> str:
    company = str(value or "").strip().upper()
    if company not in {"CSI", "RIL"}:
        raise ValueError("Pilih CSI atau RIL")
    return company


def _unwrap_rows(data: Any) -> list[dict]:
    rows = data if isinstance(data, list) else [data] if data else []
    out = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        source = row.get("json") if isinstance(row.get("json"), dict) else row
        if isinstance(source, dict):
            out.append(source)
    return out


async def taxsync_history(settings: Settings, company: str, skip: int = 0, limit: int = 20) -> list[dict]:
    org = _company(company)
    path = "to-get-upload-history-csi" if org == "CSI" else "to-get-upload-history-ril"
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{webhook_base(settings)}/webhook/{path}",
            params={"skip": max(skip, 0), "limit": min(max(limit, 1), 50)},
        )
    if response.status_code >= 400:
        raise RuntimeError("Riwayat faktur tidak tersedia")
    rows = []
    for source in _unwrap_rows(response.json()):
        rows.append(
            {
                "fileName": str(source.get("fileName") or source.get("originalFileName") or "PDF"),
                "originalFileName": source.get("originalFileName"),
                "uploadedAt": source.get("uploadedAt"),
                "emailSent": source.get("emailSent") is True or source.get("emailSent") == "true",
                "failureReason": source.get("failureReason"),
                "url": source.get("url") if str(source.get("url") or "").startswith("https://") else "",
                "title": source.get("title"),
            }
        )
    return rows


async def taxsync_customers(settings: Settings, company: str, search: str = "", skip: int = 0, limit: int = 20) -> list[dict]:
    org = _company(company)
    path = "to-get-customer-csi" if org == "CSI" else "to-get-customer-ril"
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{webhook_base(settings)}/webhook/{path}",
            params={"searchKey": search, "skip": max(skip, 0), "limit": min(max(limit, 1), 50)},
        )
    if response.status_code >= 400:
        raise RuntimeError("Customer faktur tidak tersedia")
    rows = response.json()
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        out.append(
            {
                "title": str(row.get("title") or ""),
                "alamat_email": str(row.get("alamat_email") or ""),
                "key_email": str(row.get("key_email") or ""),
                "cc_email": str(row.get("cc_email") or ""),
                "bcc_email": str(row.get("bcc_email") or ""),
            }
        )
    return out


async def taxsync_upload(settings: Settings, company: str, files: list[tuple[str, bytes]], blast_id: str) -> list[dict]:
    org = _company(company)
    path = "to-upload-tax-csi" if org == "CSI" else "to-upload-tax-ril"
    if not files:
        raise ValueError("Pilih minimal satu PDF")
    results = []
    timeout = httpx.Timeout(120.0, connect=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for name, content in files:
            if not name.lower().endswith(".pdf"):
                raise ValueError("Hanya file PDF")
            response = await client.post(
                f"{webhook_base(settings)}/webhook/{path}",
                data={"blastId": blast_id},
                files={"files": (name, content, "application/pdf")},
            )
            if response.status_code >= 400:
                results.append({"fileName": name, "emailSent": False, "failureReason": "upload_failed"})
                continue
            rows = _unwrap_rows(response.json())
            source = rows[0] if rows else {}
            results.append(
                {
                    "fileName": str(source.get("fileName") or name),
                    "emailSent": source.get("emailSent") is True or source.get("emailSent") == "true",
                    "failureReason": source.get("failureReason"),
                    "url": source.get("url") if str(source.get("url") or "").startswith("https://") else "",
                }
            )
    return results


async def taxsync_failed_zip(settings: Settings, company: str, urls: list[str]) -> tuple[bytes | None, str]:
    org = _company(company)
    clean = [str(url).strip() for url in urls if str(url).strip().startswith("https://")]
    if not clean:
        raise ValueError("Tidak ada file gagal untuk diunduh")
    timeout = httpx.Timeout(180.0, connect=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            f"{webhook_base(settings)}/webhook/to-download-failed-zip",
            json={"company": org, "urls": clean},
        )
    content_type = response.headers.get("content-type") or ""
    if response.status_code >= 400:
        raise RuntimeError("ZIP gagal terkirim tidak tersedia")
    if "json" in content_type.lower():
        return None, "Tidak ada PDF gagal"
    return response.content, _filename(response.headers, "gagal-terkirim.zip")
