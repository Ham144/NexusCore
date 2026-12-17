import json

import pytest

from app.config import Settings
from app.orchestrator import run_turn, source_events_from_tool
from app.schemas import ToolSpec, TurnRequest


@pytest.fixture(autouse=True)
def catalog_links_stay_live(monkeypatch):
    async def fake_links(_settings):
        return {"items": [], "system": {"qdrant": "live", "llm": "live"}, "local": []}

    monkeypatch.setattr("app.deps.collect_catalog_links", fake_links)


async def test_run_turn_executes_tool_then_replies():
    step = {"n": 0}

    async def complete(**kwargs):
        step["n"] += 1
        if step["n"] == 1:
            return {
                "content": "",
                "toolCalls": [
                    {
                        "id": "call_1",
                        "function": {"name": "search_products", "arguments": json.dumps({"searchKey": "cat"})},
                    }
                ],
                "usage": {"total_tokens": 4},
                "model": "test",
            }
        return {"content": "Ada cat di tool.", "toolCalls": [], "usage": {"total_tokens": 2}, "model": "test"}

    async def fake_remote(name, args, **kwargs):
        assert name == "search_products"
        return {"payload": {"data": [{"No": "CAT-1"}]}, "handoff": False}

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        result = await run_turn(
            TurnRequest(
                message="ada cat?",
                system_prompt="copilot staf",
                tools=[ToolSpec(name="search_products", description="cari produk")],
            ),
            Settings(llm_api_key="x"),
            complete=complete,
        )
    finally:
        orch.dispatch_tool = orig
    assert result.reply == "Ada cat di tool."
    assert result.tool_calls_used[0].name == "search_products"
    assert any("DATA TIDAK TEPERCAYA" in (msg.content or "") for msg in result.appended)


async def test_run_turn_rejects_tool_markup_and_synthesizes():
    step = {"n": 0}

    async def complete(**kwargs):
        step["n"] += 1
        if step["n"] == 1:
            return {
                "content": "",
                "toolCalls": [
                    {
                        "id": "call_1",
                        "function": {"name": "search_products", "arguments": '{"searchKey":"kipas"}'},
                    }
                ],
                "usage": {"total_tokens": 4},
                "model": "test",
            }
        # Keep dumping DSML instead of answering.
        return {
            "content": '<|DSML|function_calls><|DSML|invoke name="product_info">',
            "toolCalls": [],
            "usage": {"total_tokens": 2},
            "model": "test",
        }

    async def fake_remote(name, args, **kwargs):
        return {
            "payload": {
                "data": [{"No": "BF08A", "Description": "Kipas Angin", "Unit_Price": 150000}],
                "message": "ok",
            },
            "handoff": False,
        }

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        result = await run_turn(
            TurnRequest(
                message="kipas paling murah",
                system_prompt="copilot staf",
                tools=[ToolSpec(name="search_products", description="cari produk")],
                max_iter=2,
            ),
            Settings(llm_api_key="x"),
            complete=complete,
        )
    finally:
        orch.dispatch_tool = orig
    assert "BF08A" in result.reply
    assert "DSML" not in result.reply
    assert "belum bisa menyelesaikan" not in result.reply.lower()


def test_recommend_apps_source_is_ranked_app_not_provider():
    events = source_events_from_tool(
        "recommend_apps",
        {"query": "invoice RIL"},
        {"data": {"apps": [{"id": "invoice-ril", "title": "invoice RIL"}]}},
    )
    assert [row["appId"] for row in events] == ["invoice-ril"]


async def test_run_turn_emits_ranked_hub_app_not_midcsi():
    seen = []
    step = {"n": 0}

    async def complete(**kwargs):
        step["n"] += 1
        if step["n"] == 1:
            return {
                "content": "",
                "toolCalls": [
                    {
                        "id": "call_1",
                        "function": {"name": "recommend_apps", "arguments": '{"query":"invoice RIL"}'},
                    }
                ],
                "usage": {"total_tokens": 2},
                "model": "test",
            }
        return {"content": "Pakai invoice RIL.", "toolCalls": [], "usage": {"total_tokens": 1}, "model": "test"}

    async def fake_remote(name, args, **kwargs):
        assert name == "recommend_apps"
        return {"payload": {"data": {"apps": [{"id": "invoice-ril", "title": "invoice RIL"}]}}, "handoff": False}

    async def on_event(event, data):
        if event == "tool":
            seen.append(data)

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        await run_turn(
            TurnRequest(
                message="mau mencatat barang masuk dari invoice RIL, pakai aplikasi apa",
                system_prompt="copilot staf",
                tools=[ToolSpec(name="recommend_apps", description="katalog")],
            ),
            Settings(llm_api_key="x"),
            complete=complete,
            on_event=on_event,
        )
    finally:
        orch.dispatch_tool = orig
    ranked = list(dict.fromkeys(row.get("appId") for row in seen if row.get("appId")))
    assert ranked == ["invoice-ril"]
    assert all(row.get("appId") != "midcsi" for row in seen)


async def test_run_turn_lists_tools_for_capability_question():
    async def complete(**kwargs):
        raise AssertionError("LLM should not run")

    result = await run_turn(
        TurnRequest(
            message="fitur apa yang kau punya",
            system_prompt="copilot staf",
            tools=[ToolSpec(name="search_knowledge", description="cari SOP")],
        ),
        Settings(llm_api_key="x"),
        complete=complete,
    )
    assert "search_knowledge" in result.reply
    assert "Saya belum bisa" not in result.reply
    assert result.tokens_used == 0


async def test_empty_knowledge_prefetch_does_not_answer_and_calls_customer():
    seen = []
    step = {"n": 0}

    async def complete(**kwargs):
        step["n"] += 1
        roles = [msg.get("role") for msg in kwargs["messages"]]
        if step["n"] == 1:
            assert "tool" not in roles
            assert "bukan jawaban akhir" in kwargs["messages"][0]["content"]
            return {
                "content": "Data tidak ditemukan.",
                "toolCalls": [],
                "usage": {"total_tokens": 1},
                "model": "test",
            }
        if step["n"] == 2:
            return {
                "content": "",
                "toolCalls": [
                    {
                        "id": "call_customer",
                        "function": {"name": "customer_lookup", "arguments": json.dumps({"query": "putra"})},
                    }
                ],
                "usage": {"total_tokens": 2},
                "model": "test",
            }
        return {"content": "Customer NAV: Putra.", "toolCalls": [], "usage": {"total_tokens": 1}, "model": "test"}

    async def fake_remote(name, args, **kwargs):
        seen.append(name)
        if name == "search_knowledge":
            return {"payload": {"mode": "empty", "data": [], "note": "Tidak ada cuplikan."}, "handoff": False}
        assert name == "customer_lookup"
        return {"payload": {"data": [{"No": "C1", "Name": "Putra"}]}, "handoff": False}

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        result = await run_turn(
            TurnRequest(
                message="customer putra_as@indo.net.id itu ada di toko?",
                system_prompt="copilot staf",
                tools=[
                    ToolSpec(name="search_knowledge", description="knowledge"),
                    ToolSpec(name="customer_lookup", description="customer nav"),
                ],
            ),
            Settings(llm_api_key="x"),
            complete=complete,
        )
    finally:
        orch.dispatch_tool = orig
    assert seen == ["search_knowledge", "customer_lookup"]
    assert [call.name for call in result.tool_calls_used] == ["customer_lookup"]
    assert result.reply == "Customer NAV: Putra."
    assert "tidak ditemukan" not in result.reply.lower()


async def test_stock_question_is_redirected_off_mongo_copy():
    seen = []

    async def complete(**kwargs):
        if not seen:
            return {
                "content": "",
                "toolCalls": [
                    {
                        "id": "call_mongo",
                        "function": {
                            "name": "midcsi_data_query",
                            "arguments": json.dumps({"collection": "products", "filters": []}),
                        },
                    }
                ],
                "usage": {"total_tokens": 2},
                "model": "test",
            }
        return {"content": "Stok kipas ada di NAV.", "toolCalls": [], "usage": {"total_tokens": 1}, "model": "test"}

    async def fake_remote(name, args, **kwargs):
        seen.append((name, args))
        assert name == "search_products"
        assert args.get("view") == "stock"
        return {"payload": {"data": [{"No": "KIPAS", "Description": "Kipas"}]}, "handoff": False}

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        result = await run_turn(
            TurnRequest(
                message="stok kipas",
                system_prompt="copilot staf",
                tools=[
                    ToolSpec(name="search_products", description="nav"),
                    ToolSpec(name="midcsi_data_query", description="mongo"),
                ],
            ),
            Settings(llm_api_key="x"),
            complete=complete,
        )
    finally:
        orch.dispatch_tool = orig
    assert seen[0][0] == "search_products"
    assert result.tool_calls_used[0].name == "search_products"
    assert result.reply == "Stok kipas ada di NAV."


async def test_aggregate_price_still_uses_mongo_copy():
    seen = []

    async def complete(**kwargs):
        if not seen:
            return {
                "content": "",
                "toolCalls": [
                    {
                        "id": "call_mongo",
                        "function": {
                            "name": "midcsi_data_query",
                            "arguments": json.dumps(
                                {"collection": "products", "mode": "aggregate", "metrics": [{"op": "avg", "field": "Web"}]}
                            ),
                        },
                    }
                ],
                "usage": {"total_tokens": 2},
                "model": "test",
            }
        return {"content": "Rata-rata harga dari salinan.", "toolCalls": [], "usage": {"total_tokens": 1}, "model": "test"}

    async def fake_remote(name, args, **kwargs):
        seen.append(name)
        assert name == "midcsi_data_query"
        return {"payload": {"data": [{"avg_Web": 10}]}, "handoff": False}

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        result = await run_turn(
            TurnRequest(
                message="rata-rata harga produk",
                system_prompt="copilot staf",
                tools=[
                    ToolSpec(name="search_products", description="nav"),
                    ToolSpec(name="midcsi_data_query", description="mongo"),
                ],
            ),
            Settings(llm_api_key="x"),
            complete=complete,
        )
    finally:
        orch.dispatch_tool = orig
    assert seen == ["midcsi_data_query"]
    assert result.reply == "Rata-rata harga dari salinan."


async def test_catalog_question_prefetches_recommend_apps_without_midcsi():
    seen = []

    async def complete(**kwargs):
        roles = [msg.get("role") for msg in kwargs["messages"]]
        assert "tool" in roles
        blob = " ".join(str(msg.get("content") or "") for msg in kwargs["messages"])
        assert "bukti-scan" in blob
        return {
            "content": "buktiScan adalah aplikasi arsip bukti scan CSI.",
            "toolCalls": [],
            "usage": {"total_tokens": 2},
            "model": "test",
        }

    async def fake_remote(name, args, **kwargs):
        seen.append(name)
        assert name == "recommend_apps"
        return {
            "payload": {"data": {"apps": [{"id": "bukti-scan", "title": "buktiScan"}]}},
            "handoff": False,
        }

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        result = await run_turn(
            TurnRequest(
                message="bukti scan aplikasi apaan?",
                system_prompt="copilot staf NexusCore",
                tools=[ToolSpec(name="recommend_apps", description="katalog")],
            ),
            Settings(llm_api_key="x", midcsi_base_url=""),
            complete=complete,
        )
    finally:
        orch.dispatch_tool = orig
    assert seen == ["recommend_apps"]
    assert result.tool_calls_used[0].name == "recommend_apps"
    assert "buktiScan" in result.reply


async def test_down_app_tells_staff_to_report_it(monkeypatch):
    async def down_links(_settings):
        return {
            "items": [
                {
                    "id": "petty-cash",
                    "title": "petty cash",
                    "tags": ["RAG", "API"],
                    "api": "down",
                    "form": None,
                }
            ]
        }

    monkeypatch.setattr("app.deps.collect_catalog_links", down_links)

    async def complete(**kwargs):
        raise AssertionError("LLM should not run for a down app")

    result = await run_turn(
        TurnRequest(
            message="berapa kas kecil gudang?",
            system_prompt="copilot staf",
            tools=[ToolSpec(name="petty_cash_logs", description="kas kecil")],
        ),
        Settings(llm_api_key="x"),
        complete=complete,
    )
    assert result.reply == "petty cash sedang tidak tersedia. Laporkan ke IT."
    assert result.tool_calls_used == []
    assert result.tokens_used == 0


async def test_down_app_still_allows_sop_from_knowledge(monkeypatch):
    async def down_links(_settings):
        return {
            "items": [
                {
                    "id": "petty-cash",
                    "title": "petty cash",
                    "tags": ["RAG", "API"],
                    "api": "down",
                    "form": None,
                }
            ]
        }

    monkeypatch.setattr("app.deps.collect_catalog_links", down_links)

    async def complete(**kwargs):
        return {"content": "SOP kas kecil ada di Knowledge.", "toolCalls": [], "usage": {"total_tokens": 1}, "model": "test"}

    result = await run_turn(
        TurnRequest(
            message="SOP petty cash bagaimana?",
            system_prompt="copilot staf",
            tools=[ToolSpec(name="search_knowledge", description="knowledge")],
        ),
        Settings(llm_api_key="x"),
        complete=complete,
    )
    assert "Knowledge" in result.reply
    assert "Laporkan ke IT" not in result.reply


async def test_failed_http_tool_rewrites_to_report_it(monkeypatch):
    async def complete(**kwargs):
        if not kwargs.get("tools"):
            return {
                "content": "Data tidak tersedia.",
                "toolCalls": [],
                "usage": {"total_tokens": 1},
                "model": "test",
            }
        return {
            "content": "",
            "toolCalls": [
                {
                    "id": "call_1",
                    "function": {"name": "claim_list", "arguments": "{}"},
                }
            ],
            "usage": {"total_tokens": 2},
            "model": "test",
        }

    async def fake_remote(name, args, **kwargs):
        return {
            "payload": {
                "error": "aplikasi tidak tersedia",
                "unavailable": True,
                "report": "IT",
                "appId": "claim-service",
                "title": "claim service",
                "tool": name,
            },
            "handoff": False,
        }

    import app.orchestrator as orch

    orig = orch.dispatch_tool
    orch.dispatch_tool = fake_remote
    try:
        result = await run_turn(
            TurnRequest(
                message="daftar claim hari ini",
                system_prompt="copilot staf",
                tools=[ToolSpec(name="claim_list", description="daftar claim")],
            ),
            Settings(llm_api_key="x"),
            complete=complete,
        )
    finally:
        orch.dispatch_tool = orig
    assert result.reply == "claim service sedang tidak tersedia. Laporkan ke IT."
