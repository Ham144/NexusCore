from __future__ import annotations

from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app.availability import tool_http_unavailable, unavailable_payload
from app.config import Settings
from app.registry import AppDef, ToolDef, get_tool
from app.tools_client import execute_local_catalog, execute_local_knowledge


ENV_TO_SETTING = {
    "MIDCSI_BASE_URL": "midcsi_base_url",
    "PETTY_CASH_BASE_URL": "petty_cash_base_url",
    "SBIT_BASE_URL": "sbit_base_url",
    "EFORM_BASE_URL": "eform_base_url",
    "ANTRIAN_BASE_URL": "antrian_base_url",
    "INVOICE_CSI_BASE_URL": "invoice_csi_base_url",
    "INVOICE_RIL_BASE_URL": "invoice_ril_base_url",
    "STOK_OPNAME_BASE_URL": "stok_opname_base_url",
    "SERVICE_LOG_BASE_URL": "service_log_base_url",
    "CLAIM_SERVICE_BASE_URL": "claim_service_base_url",
}


def resolve_base_url(app: AppDef, settings: Settings) -> str:
    env_name = str(app.base_url_env or "").strip()
    mapped = ENV_TO_SETTING.get(env_name)
    env_val = getattr(settings, mapped, None) if mapped else None
    if env_name and env_val is None:
        env_val = getattr(settings, env_name.lower(), None)
    url = str(env_val or app.default_base_url or "").strip()
    return url.rstrip("/")


def _safe_url(base: str, path: str) -> str:
    if not path.startswith("/") or path.startswith("//") or "://" in path:
        raise ValueError("path tool tidak valid")
    parsed = urlparse(base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("base_url tidak valid")
    joined = urljoin(base + "/", path.lstrip("/"))
    if urlparse(joined).netloc != parsed.netloc:
        raise ValueError("path tool keluar dari origin")
    return joined


async def execute_http(
    app: AppDef,
    tool: ToolDef,
    args: dict[str, Any],
    settings: Settings,
    *,
    visibility: str | None = None,
    allowed_tools: list[str] | None = None,
) -> dict[str, Any]:
    base = resolve_base_url(app, settings)
    if not base:
        return {
            "payload": unavailable_payload(app.id, app.title, tool.name, detail="url kosong"),
            "handoff": False,
        }
    url = _safe_url(base, tool.path)
    headers = {"Content-Type": "application/json"}
    if settings.ai_service_key:
        headers["X-AI-Service-Key"] = settings.ai_service_key
    if visibility:
        headers["X-Agent-Visibility"] = visibility
    if allowed_tools:
        headers["X-Agent-Allowed-Tools"] = ",".join(allowed_tools)
    timeout = max(tool.timeout_ms, 1000) / 1000
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.request(tool.method.upper(), url, json=args, headers=headers)
            data = response.json()
            if response.status_code >= 400:
                if tool_http_unavailable(response.status_code):
                    return {
                        "payload": unavailable_payload(
                            app.id, app.title, tool.name, status=response.status_code
                        ),
                        "handoff": False,
                    }
                return {
                    "payload": {
                        "error": "data tidak tersedia",
                        "appId": app.id,
                        "tool": tool.name,
                        "status": response.status_code,
                    },
                    "handoff": False,
                }
    except Exception:
        return {
            "payload": unavailable_payload(app.id, app.title, tool.name),
            "handoff": False,
        }
    if isinstance(data, dict) and "payload" in data:
        return {"payload": data.get("payload"), "handoff": bool(data.get("handoff"))}
    return {"payload": data, "handoff": False}


async def dispatch_tool(
    name: str,
    args: dict[str, Any],
    *,
    settings: Settings,
    visibility: str | None = None,
    allowed_tools: list[str] | None = None,
) -> dict[str, Any]:
    pair = get_tool(name)
    if not pair:
        return {"payload": {"error": "Tool tidak dikenal", "name": name}, "handoff": False}
    app, tool = pair
    if tool.kind == "qdrant":
        vis = tool.visibility or visibility
        payload = execute_local_knowledge(settings, args, vis)
        return {"payload": payload, "handoff": False}
    if tool.kind == "catalog":
        return {"payload": execute_local_catalog(args), "handoff": False}
    if tool.kind == "handoff":
        return {"payload": {"accepted": True, "reason": str(args.get("reason") or "")}, "handoff": True}
    if tool.kind != "http":
        return {"payload": {"error": "jenis tool tidak didukung", "kind": tool.kind}, "handoff": False}
    return await execute_http(
        app, tool, args, settings, visibility=visibility, allowed_tools=allowed_tools
    )
