from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings
from app.retrieve import retrieve
from app.schemas import RetrieveResponse


async def execute_remote_tool(
    *,
    settings: Settings,
    name: str,
    args: dict[str, Any],
    customer_id: str | None,
    callback_url: str,
) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if settings.ai_service_key:
        headers["X-AI-Service-Key"] = settings.ai_service_key
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.post(
                callback_url,
                headers=headers,
                json={"name": name, "args": args, "customerId": customer_id},
            )
            data = response.json()
    except Exception:
        return {"payload": {"error": "data tidak tersedia"}, "handoff": False}
    if response.status_code >= 400:
        return {"payload": data if isinstance(data, dict) else {"error": "tool gagal"}, "handoff": False}
    if isinstance(data, dict) and "payload" in data:
        return {"payload": data.get("payload"), "handoff": bool(data.get("handoff"))}
    return {"payload": data, "handoff": False}


def knowledge_rooms(rows: list[dict]) -> tuple[bool, list[dict]]:
    by_id: dict[str, dict] = {}
    for row in rows:
        app_id = str(row.get("appId") or "").strip() or "(tanpa ruang)"
        score = float(row.get("score") or 0)
        current = by_id.get(app_id) or {
            "appId": "" if app_id == "(tanpa ruang)" else app_id,
            "appTitle": str(row.get("appTitle") or "").strip() or app_id,
            "score": 0.0,
            "docs": [],
        }
        current["score"] = max(current["score"], score)
        title = str(row.get("title") or "").strip()
        if title and title not in current["docs"]:
            current["docs"].append(title)
        if row.get("appTitle"):
            current["appTitle"] = str(row.get("appTitle") or "").strip()
        by_id[app_id] = current
    rooms = sorted(by_id.values(), key=lambda item: -item["score"])
    if len(rooms) < 2:
        return False, rooms
    best = rooms[0]["score"]
    close = [room for room in rooms if room["score"] >= best * 0.72 or best - room["score"] <= 0.12]
    return len(close) >= 2, rooms


def knowledge_tutorials_ambiguous(rows: list[dict]) -> bool:
    slugs = []
    for row in rows:
        if str(row.get("sourceKind") or "") != "pdf-tutorial":
            continue
        slug = str(row.get("slug") or "").strip()
        if slug and slug not in slugs:
            slugs.append(slug)
    return len(slugs) >= 2


def knowledge_from_retrieve(result: RetrieveResponse, q: str) -> dict:
    data = [row.model_dump(by_alias=True) for row in result.data]
    room_ambiguous, rooms = knowledge_rooms(data)
    tutorial_ambiguous = knowledge_tutorials_ambiguous(data)
    ambiguous = room_ambiguous or tutorial_ambiguous
    if tutorial_ambiguous:
        note = "Beberapa IK tutorial cocok. Jangan gabungkan prosedur. Sebutkan judul IK itu dan minta staf pilih."
    elif room_ambiguous:
        note = "Beberapa ruang Knowledge cocok. Jangan gabungkan prosedur. Sebutkan ruang itu dan minta staf pilih dengan /id."
    else:
        note = result.note
    return {
        "query": q,
        "mode": result.mode,
        "data": data,
        "rooms": rooms,
        "ambiguous": ambiguous,
        "tutorialAmbiguous": tutorial_ambiguous,
        "note": note,
    }


def execute_local_catalog(args: dict[str, Any]) -> dict:
    from app.catalog import recommend_apps

    try:
        return recommend_apps(args)
    except Exception as exc:
        return {"error": "katalog aplikasi tidak tersedia", "detail": exc.__class__.__name__}


def execute_local_knowledge(settings: Settings, args: dict[str, Any], visibility: str | None) -> dict:
    q = str(args.get("q") or "").strip()
    app_id = str(args.get("appId") or args.get("app_id") or "").strip()
    if len(q) < 2:
        return {"error": "q minimal 2 karakter"}
    if app_id:
        from app.knowledge_store import room_is_active

        if not room_is_active(app_id):
            return {"error": "ruang tidak aktif atau sudah dihapus"}
    result = retrieve(settings, q, top_k=settings.top_k, visibility=visibility, app_id=app_id or None)
    return knowledge_from_retrieve(result, q)
