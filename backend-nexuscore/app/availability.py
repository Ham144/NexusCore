from __future__ import annotations

import json
import re
from typing import Any

from app.app_forms import RECAP_ASK_RE, TAX_ASK_RE
from app.guardrails import nav_live_product_question, sales_order_lookup, should_follow_up_operational
from app.knowledge_store import list_rooms
from app.registry import get_tool

GENERIC_TOKENS = {
    "stok",
    "stock",
    "harga",
    "status",
    "daftar",
    "data",
    "aplikasi",
    "form",
    "scan",
    "invoice",
    "gudang",
    "customer",
    "barang",
    "produk",
    "service",
    "return",
    "retur",
    "vendor",
    "warehouse",
    "csi",
    "ril",
    "nav",
    "soap",
    "approval",
}

DISPLAY_TITLES = {
    "midcsi": "MIDCSI",
}

SOP_RE = re.compile(
    r"\b(sop|panduan|tutorial|instruksi|intruksi|dokumentasi kerja|"
    r"cara\s+(buat|membuat|pakai|memakai|login|buka)|ik[\s-]?\d+)\b",
    re.I,
)
OPERATIONAL_RE = re.compile(
    r"\b(berapa|daftar|list|status|cari|stok|harga|ttb|filter|ringkasan|"
    r"kunjungan|booking|selisih|kas kecil|faktur|rekap|usage|"
    r"kirim faktur|unggah|siapkan|sales order|piutang|overdue|"
    r"customer|pelanggan|toko)\b",
    re.I,
)
DOWN_LIST_RE = re.compile(
    r"(aplikasi|app|tools|layanan).{0,28}(down|mati|tidak terhubung|tidak tersedia)|"
    r"(mana|apa).{0,16}(yang )?(down|tidak terhubung)|"
    r"\bapi down\b",
    re.I,
)
MIDCSI_ASK_RE = re.compile(
    r"\b(midcsi|mid csi|nav|stok|stock|harga|price|sku|customer|pelanggan|"
    r"piutang|overdue|sales order|nomor so|draf sales)\b",
    re.I,
)


def display_title(app_id: str, title: str = "") -> str:
    if app_id in DISPLAY_TITLES:
        return DISPLAY_TITLES[app_id]
    return str(title or app_id).strip() or app_id


def unavailable_sentence(titles: list[str]) -> str:
    names = [str(title).strip() for title in titles if str(title).strip()]
    if not names:
        names = ["Aplikasi itu"]
    if len(names) == 1:
        subject = names[0]
    elif len(names) == 2:
        subject = f"{names[0]} dan {names[1]}"
    else:
        subject = f"{', '.join(names[:-1])}, dan {names[-1]}"
    return f"{subject} sedang tidak tersedia. Laporkan ke IT."


def connected_sentence() -> str:
    return "Layanan aplikasi yang dicek sedang terhubung."


def _norm(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _haystack(message: str) -> str:
    return f" {_norm(message)} "


def item_is_down(item: dict[str, Any] | None) -> bool:
    if not item:
        return False
    tags = item.get("tags") or []
    if "API" in tags and item.get("api") == "down":
        return True
    if "Form" in tags and item.get("form") == "down":
        return True
    return False


def down_items(links: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [item for item in (links or {}).get("items") or [] if item_is_down(item)]


def _room_map() -> dict[str, dict]:
    return {str(room.get("id") or ""): room for room in list_rooms() if room.get("id")}


def _phrases_for(item: dict[str, Any], room: dict[str, Any] | None) -> list[str]:
    app_id = str(item.get("id") or "")
    phrases = [app_id, str(item.get("title") or "")]
    if room:
        phrases.append(str(room.get("title") or ""))
        phrases.extend(str(row) for row in (room.get("keywords") or []))
    out: list[str] = []
    for raw in phrases:
        phrase = _norm(raw)
        if not phrase or phrase in out:
            continue
        words = phrase.split()
        if len(words) == 1 and words[0] in GENERIC_TOKENS:
            continue
        out.append(phrase)
    return out


def message_targets_app(message: str, item: dict[str, Any], room: dict[str, Any] | None = None) -> bool:
    app_id = str(item.get("id") or "")
    if room is None:
        room = _room_map().get(app_id)
    hay = _haystack(message)
    if app_id == "n8n-penggunaan-app":
        return bool(RECAP_ASK_RE.search(message or "") or " rekap penggunaan aplikasi " in hay)
    if app_id == "n8n-email-formater":
        return bool(TAX_ASK_RE.search(message or "") or " taxsync " in hay)
    if app_id == "midcsi":
        if MIDCSI_ASK_RE.search(message or "") or nav_live_product_question(message) or should_follow_up_operational(message):
            return True
        if sales_order_lookup(message):
            return True
    for phrase in _phrases_for(item, room):
        if f" {phrase} " in hay:
            return True
    return False


def knowledge_only_question(message: str) -> bool:
    source = message or ""
    if OPERATIONAL_RE.search(source):
        return False
    return bool(SOP_RE.search(source))


def targeted_down_apps(
    message: str,
    links: dict[str, Any] | None,
    *,
    knowledge_app_id: str | None = None,
) -> list[dict[str, Any]]:
    rooms = _room_map()
    down = down_items(links)
    wanted: list[dict[str, Any]] = []
    mention = str(knowledge_app_id or "").strip()
    for item in down:
        app_id = str(item.get("id") or "")
        room = rooms.get(app_id)
        if mention and mention == app_id:
            wanted.append(item)
            continue
        if message_targets_app(message, item, room):
            wanted.append(item)
    return wanted


def chat_down_reply(
    message: str,
    links: dict[str, Any] | None,
    *,
    knowledge_app_id: str | None = None,
) -> str:
    source = str(message or "").strip()
    if not source:
        return ""
    if DOWN_LIST_RE.search(source):
        titles = [display_title(str(item.get("id") or ""), str(item.get("title") or "")) for item in down_items(links)]
        return unavailable_sentence(titles) if titles else connected_sentence()
    if knowledge_only_question(source):
        return ""
    hits = targeted_down_apps(source, links, knowledge_app_id=knowledge_app_id)
    if not hits:
        return ""
    titles = [display_title(str(item.get("id") or ""), str(item.get("title") or "")) for item in hits]
    return unavailable_sentence(titles)


async def live_down_reply(message: str, settings, *, knowledge_app_id: str | None = None) -> str:
    from app.deps import collect_catalog_links

    links = await collect_catalog_links(settings)
    return chat_down_reply(message, links, knowledge_app_id=knowledge_app_id)


def unavailable_payload(app_id: str, title: str, tool: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "error": "aplikasi tidak tersedia",
        "unavailable": True,
        "report": "IT",
        "appId": app_id,
        "title": display_title(app_id, title),
        "tool": tool,
    }
    payload.update({key: value for key, value in extra.items() if value is not None})
    return payload


def tool_http_unavailable(status: int | None) -> bool:
    if status is None:
        return True
    return status in {401, 403, 408, 429} or status >= 500


def payload_unavailable(payload: Any) -> bool:
    return isinstance(payload, dict) and payload.get("unavailable") is True


def _parse_tool_payload(content: str) -> dict | None:
    raw = str(content or "").split("\n")[-1]
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def unavailable_from_tools(messages: list[dict], message: str = "") -> str:
    failed: list[str] = []
    succeeded_apps: set[str] = set()
    for msg in messages:
        if msg.get("role") != "tool":
            continue
        name = str(msg.get("toolName") or msg.get("tool_name") or "")
        payload = _parse_tool_payload(str(msg.get("content") or ""))
        pair = get_tool(name) if name else None
        app_id = ""
        title = ""
        if pair:
            app_id = pair[0].id
            title = pair[0].title
        if isinstance(payload, dict):
            app_id = str(payload.get("appId") or app_id)
            title = str(payload.get("title") or title)
        if payload_unavailable(payload):
            label = display_title(app_id, title)
            if label not in failed:
                failed.append(label)
            continue
        if app_id and isinstance(payload, dict) and not payload.get("error"):
            succeeded_apps.add(display_title(app_id, title))
    remaining = [title for title in failed if title not in succeeded_apps]
    if not remaining:
        return ""
    if message and knowledge_only_question(message):
        return ""
    return unavailable_sentence(remaining)
