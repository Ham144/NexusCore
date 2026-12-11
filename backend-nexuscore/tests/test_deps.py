import httpx

from app.config import Settings
from app.deps import collect_deps, reset_deps_cache, tools_list_path
from app.registry import get_tool, load_catalog


def setup_function():
    load_catalog.cache_clear()
    reset_deps_cache()


def test_midcsi_probe_is_tools_list_not_search_products():
    app, _ = get_tool("search_products")
    assert tools_list_path(app) == "/api/v1/apps/midcsi/tools"


async def test_midcsi_200_ok_timeout_down_disabled_not_wired():
    settings = Settings(
        midcsi_base_url="http://hub.test",
        petty_cash_base_url="http://pc.test",
        ai_service_key="k",
        llm_base_url="",
        qdrant_url="http://127.0.0.1:9",
    )

    async def http_get(url, *, headers, timeout):
        assert headers.get("X-AI-Service-Key") == "k"
        if url.endswith("/api/v1/apps/midcsi/tools"):
            return 200, '{"tools":[]}'
        raise httpx.TimeoutException("slow")

    payload = await collect_deps(settings, http_get=http_get, use_cache=False)
    by_id = {row["id"]: row for row in payload["apps"]}
    assert by_id["midcsi"]["status"] == "ok"
    assert by_id["midcsi"]["http"] == 200
    assert "search_products" not in by_id["midcsi"]["url"]
    assert by_id["petty-cash"]["status"] == "down"
    assert by_id["petty-cash"]["detail"] == "timeout"
    assert by_id["s-bit"]["status"] == "not_wired"
    assert by_id["s-bit"]["enabled"] is False
    assert payload["llm"]["status"] == "skip"


async def test_401_is_unauthorized_not_down():
    settings = Settings(midcsi_base_url="http://hub.test", petty_cash_base_url="", llm_base_url="")

    async def http_get(url, *, headers, timeout):
        return 401, "nope"

    payload = await collect_deps(settings, http_get=http_get, use_cache=False)
    midcsi = next(row for row in payload["apps"] if row["id"] == "midcsi")
    assert midcsi["status"] == "unauthorized"


async def test_cache_returns_second_call_without_http():
    settings = Settings(midcsi_base_url="http://hub.test", llm_base_url="")
    calls = {"n": 0}

    async def http_get(url, *, headers, timeout):
        calls["n"] += 1
        return 200, "{}"

    first = await collect_deps(settings, http_get=http_get, use_cache=True)
    n_after_first = calls["n"]
    second = await collect_deps(settings, http_get=http_get, use_cache=True)
    assert first["cached"] is False
    assert second["cached"] is True
    assert n_after_first > 0
    assert calls["n"] == n_after_first
