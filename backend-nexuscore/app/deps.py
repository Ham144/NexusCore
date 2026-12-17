from __future__ import annotations

import time
from typing import Any, Awaitable, Callable

import httpx

from app.config import Settings
from app.http_tools import resolve_base_url
from app.registry import AppDef, all_apps

CACHE_TTL_SEC = 30.0
PROBE_TIMEOUT = 2.5

HttpGet = Callable[..., Awaitable[tuple[int, str]]]

_cache: tuple[float, dict[str, Any]] | None = None


def reset_deps_cache() -> None:
    global _cache
    _cache = None


async def default_http_get(url: str, *, headers: dict[str, str], timeout: float) -> tuple[int, str]:
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.get(url, headers=headers, follow_redirects=True)
        return response.status_code, (response.text or "")[:240]


def tools_list_path(app: AppDef) -> str | None:
    for tool in app.tools:
        if tool.kind != "http" or not tool.path.startswith("/"):
            continue
        if "/tools/" in tool.path:
            return tool.path.rsplit("/", 1)[0]
        return tool.path
    return "/health" if app.default_base_url or app.base_url_env else None


def _headers(settings: Settings) -> dict[str, str]:
    if settings.ai_service_key:
        return {"X-AI-Service-Key": settings.ai_service_key}
    return {}


def _classify(status: int, text: str) -> dict[str, Any]:
    if status in (401, 403):
        return {"status": "unauthorized", "http": status}
    if 200 <= status < 300:
        return {"status": "ok", "http": status}
    return {"status": "down", "http": status, "detail": text[:80]}


async def probe_url(url: str, settings: Settings, http_get: HttpGet) -> dict[str, Any]:
    try:
        status, text = await http_get(url, headers=_headers(settings), timeout=PROBE_TIMEOUT)
    except httpx.TimeoutException:
        return {"status": "down", "detail": "timeout", "url": url}
    except Exception as exc:
        return {"status": "down", "detail": exc.__class__.__name__, "url": url}
    row = _classify(status, text)
    row["url"] = url
    return row


def probe_qdrant(settings: Settings) -> dict[str, Any]:
    try:
        from qdrant_client import QdrantClient

        client = QdrantClient(url=settings.qdrant_url, prefer_grpc=False)
        info = client.get_collection(settings.qdrant_collection)
        return {"status": "ok", "detail": f"ok:{info.points_count}"}
    except Exception as exc:
        return {"status": "down", "detail": exc.__class__.__name__}


async def probe_llm(settings: Settings, http_get: HttpGet) -> dict[str, Any]:
    base = str(settings.llm_base_url or "").rstrip("/")
    if not base:
        return {"status": "skip", "detail": "LLM_BASE_URL kosong"}
    url = f"{base}/models"
    headers = {}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    try:
        status, text = await http_get(url, headers=headers, timeout=PROBE_TIMEOUT)
    except Exception as exc:
        return {"status": "down", "detail": exc.__class__.__name__, "url": url}
    row = _classify(status, text)
    row["url"] = url
    return row


def _app_kind(app: AppDef) -> str:
    kinds = {tool.kind for tool in app.tools if tool.kind}
    if "qdrant" in kinds and not any(k == "http" for k in kinds):
        return "qdrant"
    if any(tool.kind == "http" for tool in app.tools):
        return "http"
    return "other"


def form_probe_targets(settings: Settings) -> dict[str, list[str]]:
    from app.app_forms import recap_form_url

    recap = recap_form_url(settings)
    tax_csi = str(getattr(settings, "taxsync_csi_url", "") or "").strip()
    tax_ril = str(getattr(settings, "taxsync_ril_url", "") or "").strip()
    return {
        "n8n-penggunaan-app": [recap] if recap else [],
        "n8n-email-formater": [url for url in (tax_csi, tax_ril) if url],
    }


async def probe_form(app_id: str, urls: list[str], settings: Settings, http_get: HttpGet) -> dict[str, Any]:
    row: dict[str, Any] = {"id": app_id, "kind": "form", "enabled": True}
    if not urls:
        row["status"] = "down"
        row["detail"] = "url kosong"
        return row
    results = [await probe_url(url, settings, http_get) for url in urls]
    if all(item.get("status") == "ok" for item in results):
        row["status"] = "ok"
        return row
    row["status"] = "down"
    failed = next((item for item in results if item.get("status") != "ok"), results[0])
    row["detail"] = failed.get("detail") or failed.get("status") or "down"
    return row


async def probe_app(app: AppDef, settings: Settings, http_get: HttpGet) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": app.id,
        "title": app.title,
        "enabled": app.enabled,
        "kind": _app_kind(app),
    }
    if not app.enabled:
        row["status"] = "not_wired"
        return row
    if row["kind"] == "qdrant":
        q = probe_qdrant(settings)
        row.update(q)
        return row
    path = tools_list_path(app)
    if not path:
        row["status"] = "not_wired"
        row["detail"] = "tidak ada path HTTP"
        return row
    base = resolve_base_url(app, settings)
    if not base:
        row["status"] = "down"
        row["detail"] = "url kosong"
        return row
    row.update(await probe_url(f"{base}{path}", settings, http_get))
    return row


async def collect_deps(
    settings: Settings,
    *,
    http_get: HttpGet | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    global _cache
    now = time.monotonic()
    if use_cache and _cache and now - _cache[0] < CACHE_TTL_SEC:
        return _cache[1]
    getter = http_get or default_http_get
    qdrant = probe_qdrant(settings)
    llm = await probe_llm(settings, getter)
    apps = [await probe_app(app, settings, getter) for app in all_apps()]
    forms = [
        await probe_form(app_id, urls, settings, getter)
        for app_id, urls in form_probe_targets(settings).items()
    ]
    payload = {
        "ok": True,
        "cached": False,
        "ttlSec": CACHE_TTL_SEC,
        "qdrant": qdrant,
        "llm": llm,
        "apps": apps,
        "forms": forms,
    }
    _cache = (now, {**payload, "cached": True})
    return payload


def _public_link_status(probe_status: str | None, *, enabled: bool = True) -> str:
    if not enabled or probe_status in {"not_wired", "skip", None, ""}:
        return "catalog"
    if probe_status == "ok":
        return "live"
    return "down"


def _has_http_tools(app) -> bool:
    return any(tool.kind == "http" for tool in app.tools)


async def collect_catalog_links(settings: Settings) -> dict[str, Any]:
    from app.knowledge_store import list_rooms

    deps = await collect_deps(settings)
    qdrant_status = (deps.get("qdrant") or {}).get("status")
    llm_status = (deps.get("llm") or {}).get("status")
    rag_status = "live" if qdrant_status == "ok" else "down"
    probes = {row["id"]: row for row in (deps.get("apps") or [])}
    forms = {row["id"]: row for row in (deps.get("forms") or [])}
    registry = {app.id: app for app in all_apps()}
    form_ids = set(form_probe_targets(settings))

    rooms = list_rooms()
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for room in rooms:
        room_id = str(room.get("id") or "")
        if not room_id:
            continue
        seen.add(room_id)
        app = registry.get(room_id)
        tags = ["RAG"]
        api_status = None
        form_status = None
        if app and _has_http_tools(app):
            tags.append("API")
            probe = probes.get(room_id) or {}
            api_status = _public_link_status(probe.get("status"), enabled=bool(app.enabled))
        if room_id in form_ids:
            tags.append("Form")
            probe = forms.get(room_id) or {}
            form_status = _public_link_status(probe.get("status"), enabled=True)
        live = api_status == "live" or form_status == "live"
        items.append(
            {
                "id": room_id,
                "title": room.get("title") or room_id,
                "description": room.get("description") or "",
                "kind": room.get("kind") or "app",
                "url": room.get("url") or "",
                "iconUrl": room.get("iconUrl") or None,
                "tags": tags,
                "rag": rag_status,
                "api": api_status,
                "form": form_status,
                "live": live,
            }
        )

    for app in all_apps():
        if app.id in seen or not _has_http_tools(app):
            continue
        probe = probes.get(app.id) or {}
        api_status = _public_link_status(probe.get("status"), enabled=bool(app.enabled))
        items.append(
            {
                "id": app.id,
                "title": app.title,
                "description": "",
                "kind": "app",
                "url": "",
                "iconUrl": None,
                "tags": ["API"],
                "rag": None,
                "api": api_status,
                "live": api_status == "live",
            }
        )

    return {
        "system": {
            "qdrant": "live" if qdrant_status == "ok" else "down",
            "llm": _public_link_status(llm_status, enabled=llm_status != "skip"),
        },
        "local": [
            {"id": "recommend_apps", "title": "Katalog CSI WORK", "tag": "Lokal", "status": "live"},
            {"id": "search_knowledge", "title": "Knowledge", "tag": "Lokal", "status": rag_status},
        ],
        "items": items,
    }
