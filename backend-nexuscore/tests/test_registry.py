from unittest.mock import AsyncMock, MagicMock, patch

from app.config import Settings
from app.http_tools import _safe_url, execute_http, resolve_base_url
from app.registry import all_apps, enabled_apps, get_tool, load_catalog, specs_for_turn


def setup_module():
    load_catalog.cache_clear()


def test_catalog_enables_midcsi_and_petty_cash():
    ids = {app.id for app in all_apps()}
    assert "midcsi" in ids
    assert "petty-cash" in ids
    assert "catur-pos" in ids
    assert "s-bit" in ids
    enabled = {app.id for app in enabled_apps()}
    assert "nexus-knowledge" in enabled
    assert "midcsi" in enabled
    assert "petty-cash" in enabled
    assert "claim-service" in enabled
    midcsi = next(app for app in all_apps() if app.id == "midcsi")
    assert "center" not in midcsi.title.lower()


def test_midcsi_search_products_is_http_path():
    pair = get_tool("search_products")
    assert pair
    app, tool = pair
    assert app.id == "midcsi"
    assert tool.kind == "http"
    assert tool.path.endswith("/search_products")
    assert get_tool("petty_cash_list") is None
    hub_query = get_tool("midcsi_data_query")
    assert hub_query
    assert hub_query[0].id == "midcsi"
    assert hub_query[1].path.endswith("/midcsi_data_query")
    assert hub_query[1].kind == "http"
    catalog = get_tool("recommend_apps")
    assert catalog
    assert catalog[0].id == "nexus-knowledge"
    assert catalog[1].kind == "catalog"
    assert get_tool("hub_apps") is None
    knowledge = get_tool("search_knowledge")
    assert knowledge
    assert knowledge[0].id == "nexus-knowledge"
    assert knowledge[1].kind == "qdrant"


def test_routing_descriptions_match_hub_catalog():
    import re
    from pathlib import Path

    hub = Path("/home/ham/csi/midcsi_ecosystem_center/backend-midsci/tools/midcsi/catalog.js")
    assert hub.is_file()
    text = hub.read_text(encoding="utf-8")
    staff = text.split("export const MIDCSI_TOOLS", 1)[1]
    found = {}
    pattern = re.compile(
        r'name:\s*"([^"]+)"\s*,\s*(?:top_k:\s*[^,]+,\s*)?description:\s*\n\s*"([^"]*)"\s*,\s*kind:\s*"[^"]+"\s*,\s*internal:\s*"([^"]+)"',
        re.S,
    )
    for name, description, internal in pattern.findall(staff):
        if internal == name:
            found[name] = description
    load_catalog.cache_clear()
    nexus = {}
    for app in load_catalog().apps:
        for tool in app.tools:
            nexus[tool.name] = tool.description
    shared = [
        "search_products",
        "product_detail",
        "stock_by_location",
        "customer_lookup",
        "midcsi_data_query",
    ]
    for name in shared:
        assert found[name] == nexus[name], name


def test_petty_cash_tools_hit_nest_not_hub():
    pair = get_tool("petty_cash_warehouses")
    assert pair
    app, tool = pair
    assert app.id == "petty-cash"
    assert tool.kind == "http"
    assert tool.path == "/api/apps/petty-cash/tools/petty_cash_warehouses"
    assert get_tool("petty_cash_logs")
    assert get_tool("petty_cash_analytics")
    assert get_tool("petty_cash_categories")
    assert get_tool("petty_cash_budget")
    assert get_tool("petty_cash_create") is None
    assert all("/flow-log/new" not in (tool.path or "") for tool in app.tools)
    settings = Settings(petty_cash_base_url="http://127.0.0.1:3001")
    assert resolve_base_url(app, settings) == "http://127.0.0.1:3001"
    fallback = resolve_base_url(app, Settings(petty_cash_base_url=""))
    assert fallback == "http://192.168.169.20"


def test_claim_service_tools_hit_production_host():
    pair = get_tool("claim_list")
    assert pair
    app, tool = pair
    assert app.id == "claim-service"
    assert app.enabled is True
    assert tool.path == "/api/apps/claim-service/tools/claim_list"
    assert get_tool("claim_status_summary")
    settings = Settings(claim_service_base_url="http://192.168.169.26:8080")
    assert resolve_base_url(app, settings) == "http://192.168.169.26:8080"
    fallback = resolve_base_url(app, Settings(claim_service_base_url=""))
    assert fallback == "http://192.168.169.26:8080"


def test_http_apps_do_not_fall_back_to_midcsi():
    load_catalog.cache_clear()
    midcsi_only = Settings(
        midcsi_base_url="http://midcsi.test:7047",
        petty_cash_base_url="",
        sbit_base_url="",
        eform_base_url="",
    )
    for app in all_apps():
        if app.id in {"midcsi", "nexus-knowledge"}:
            continue
        if not app.tools:
            continue
        url = resolve_base_url(app, midcsi_only)
        assert "midcsi.test" not in url
        if app.id == "s-bit":
            assert app.base_url_env == "SBIT_BASE_URL"
            assert url == "http://192.168.169.4:1990"
    empty = Settings(midcsi_base_url="http://midcsi.test:7047", sbit_base_url="")
    sbit = next(app for app in all_apps() if app.id == "s-bit")
    bare = sbit.model_copy(update={"default_base_url": "", "base_url_env": "SBIT_BASE_URL"})
    assert resolve_base_url(bare, empty) == ""


def test_hub_midcsi_subset_keeps_petty_cash_tools():
    names = {spec["function"]["name"] for spec in specs_for_turn(["search_products"])}
    assert "search_products" in names
    assert "product_detail" not in names
    assert "petty_cash_warehouses" in names
    assert "petty_cash_logs" in names


def test_strict_turn_drops_other_apps():
    names = {spec["function"]["name"] for spec in specs_for_turn(["search_products"], strict=True)}
    assert "search_products" in names
    assert "petty_cash_warehouses" not in names
    avail = {spec["function"]["name"] for spec in specs_for_turn(["product_availability"], strict=True)}
    assert "product_availability" in avail
    assert "search_products" not in avail


def test_http_path_cannot_escape_origin():
    url = _safe_url("http://127.0.0.1:7047", "/api/v1/apps/midcsi/tools/search_products")
    assert url.startswith("http://127.0.0.1:7047/")
    try:
        _safe_url("http://127.0.0.1:7047", "https://evil.example/x")
        assert False
    except ValueError:
        pass


async def test_execute_http_posts_service_key_to_petty_cash():
    app, tool = get_tool("petty_cash_warehouses")
    settings = Settings(petty_cash_base_url="http://127.0.0.1:3001", ai_service_key="k")
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"payload": {"data": [{"id": "w1", "name": "SMD"}]}}
    holder = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            holder["client"] = self
            self.request = AsyncMock(return_value=response)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    with patch("app.http_tools.httpx.AsyncClient", FakeClient):
        result = await execute_http(app, tool, {"searchKey": "smd"}, settings)
    assert result["payload"]["data"][0]["name"] == "SMD"
    method, url = holder["client"].request.call_args.args[:2]
    assert method == "POST"
    assert url == "http://127.0.0.1:3001/api/apps/petty-cash/tools/petty_cash_warehouses"
    assert holder["client"].request.call_args.kwargs["headers"]["X-AI-Service-Key"] == "k"
