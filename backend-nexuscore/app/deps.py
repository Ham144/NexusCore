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
        response = await client.get(url, headers=headers)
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
    payload = {
        "ok": True,
        "cached": False,
        "ttlSec": CACHE_TTL_SEC,
        "qdrant": qdrant,
        "llm": llm,
        "apps": apps,
    }
    _cache = (now, {**payload, "cached": True})
    return payload
