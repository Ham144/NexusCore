from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

from app.availability import live_down_reply, unavailable_from_tools
from app.config import Settings
from app.guardrails import (
    FINAL_ANSWER_NUDGE,
    TUTORIAL_ANSWER_NUDGE,
    append_tutorial_pages,
    last_knowledge_payload,
    action_from_messages,
    capability_reply,
    expand_empty_tool_reply,
    is_self_capability_question,
    KNOWLEDGE_MISS_NOTE,
    claims_empty,
    knowledge_payload_empty,
    catalog_prefetch,
    knowledge_prefetch,
    looks_like_tool_markup,
    nav_live_product_question,
    present_reply,
    redirect_live_nav,
    sales_order_lookup,
    should_follow_up_operational,
    synthesize_reply_from_tools,
    wrap_tool_result,
)
from app.llm import complete_chat, resolve_model, to_llm_messages, window_messages
from app.http_tools import dispatch_tool
from app.registry import specs_for_turn
from app.retrieve import exact_needles
from app.schemas import ChatMessage, ToolCallUsed, TurnRequest, TurnResult


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _knowledge_slugs(result: dict) -> list[str]:
    payload = result.get("payload") if isinstance(result, dict) else None
    rows = payload.get("data") if isinstance(payload, dict) else None
    out = []
    for row in rows or []:
        slug = str((row or {}).get("slug") or "").strip()
        if slug and slug not in out:
            out.append(slug)
    return out


def source_events_from_tool(name: str, args: dict | None = None, payload: dict | None = None) -> list[dict]:
    args = args or {}
    payload = payload if isinstance(payload, dict) else {}
    if name == "search_knowledge":
        slugs = _knowledge_slugs({"payload": payload})
        rooms = []
        for value in [args.get("appId"), *[row.get("appId") for row in payload.get("data") or [] if isinstance(row, dict)]]:
            room = str(value or "").strip()
            if room and room not in rooms:
                rooms.append(room)
        if not rooms:
            return [
                {
                    "name": name,
                    "appId": "",
                    "scope": "exact" if exact_needles(str(args.get("q") or "")) else "missing",
                    "slugs": slugs,
                }
            ]
        return [{"name": name, "appId": room, "scope": "room", "slugs": slugs} for room in rooms]
    if name == "recommend_apps":
        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        apps = (data or {}).get("apps") or []
        return [
            {"name": "recommend_apps", "appId": str(app.get("id") or "").strip(), "scope": "catalog"}
            for app in apps
            if isinstance(app, dict) and str(app.get("id") or "").strip()
        ]
    return [{"name": name, "appId": "", "scope": ""}]


def _stated_quantities(text: str) -> list[int]:
    import re

    found: list[int] = []
    pattern = re.compile(
        r"(?:\b(?:qty|jumlah|sebanyak|ambil|minta|pesan|order(?:kan)?)\s*[:=]?\s*(\d{1,4})\b|\b(\d{1,4})\s*(?:pcs|buah|unit|btl|box|dus|pack|pak)\b)",
        re.I,
    )
    for match in pattern.finditer(text or ""):
        raw = match.group(1) or match.group(2)
        n = int(raw)
        if n >= 1:
            found.append(n)
    return found


def _line_qty(line: dict) -> int:
    raw = line.get("qty", line.get("Qty", line.get("quantity", line.get("jumlah", 1))))
    try:
        n = int(float(raw))
    except (TypeError, ValueError):
        return 1
    return n if n >= 1 else 1


def _apply_stated_qty(args: dict, text: str) -> dict:
    lines = args.get("lines")
    if isinstance(lines, str):
        try:
            lines = json.loads(lines)
        except json.JSONDecodeError:
            return args
    stated = _stated_quantities(text)
    if not isinstance(lines, list) or not lines or not stated:
        return args
    next_lines = [dict(line) if isinstance(line, dict) else {} for line in lines]
    if len(stated) == 1:
        for line in next_lines:
            if _line_qty(line) <= 1:
                line["qty"] = stated[0]
    elif len(stated) == len(next_lines):
        for line, qty in zip(next_lines, stated):
            line["qty"] = qty
    return {**args, "lines": next_lines}


def _parse_args(raw: Any) -> dict:
    if isinstance(raw, dict):
        return dict(raw)
    try:
        parsed = json.loads(raw or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _dump_message(msg: dict) -> ChatMessage:
    return ChatMessage.model_validate(
        {
            "role": msg.get("role"),
            "content": msg.get("content") or "",
            "context": msg.get("context"),
            "toolCallId": msg.get("toolCallId") or msg.get("tool_call_id"),
            "toolName": msg.get("toolName") or msg.get("tool_name"),
            "toolCalls": msg.get("toolCalls") or msg.get("tool_calls"),
        }
    )


async def run_turn(
    request: TurnRequest,
    settings: Settings,
    on_event: Callable[[str, dict], Awaitable[None] | None] | None = None,
    complete=None,
) -> TurnResult:
    started = time.perf_counter()
    history = [msg.model_dump(by_alias=True) for msg in request.history]
    if not history or history[-1].get("role") != "user" or history[-1].get("content") != request.message:
        history.append({"role": "user", "content": request.message, "createdAt": _now()})
    requested = [tool.name for tool in request.tools] if request.tools else None
    strict = bool(request.tools_strict) or request.visibility == "public"
    spec_tools = specs_for_turn(requested, strict=strict)
    tools_by_name = {spec["function"]["name"]: True for spec in spec_tools}
    complete_fn = complete or complete_chat
    model, fallback = resolve_model(settings, request.model_mode, request.llm)
    timeout_ms = 60000 if request.model_mode == "kuat" else 30000
    tokens_used = 0
    prompt_tokens = 0
    completion_tokens = 0
    tool_calls_used: list[ToolCallUsed] = []
    reply = ""
    handoff = False
    used_model = model
    llm_error = None
    streamed = False
    knowledge_miss = False

    async def emit(event: str, data: dict) -> None:
        nonlocal streamed
        if event == "token":
            streamed = True
        if on_event:
            maybe = on_event(event, data)
            if hasattr(maybe, "__await__"):
                await maybe

    down_reply = await live_down_reply(
        request.message, settings, knowledge_app_id=request.knowledge_app_id
    )
    if down_reply:
        reply = down_reply
        history.append({"role": "assistant", "content": reply})
        for i in range(0, len(reply), 48):
            await emit("token", {"text": reply[i : i + 48]})
        user_indexes = [i for i, msg in enumerate(history) if msg.get("role") == "user"]
        cut = user_indexes[-1] + 1 if user_indexes else 0
        return TurnResult(
            reply=reply,
            appended=[_dump_message(msg) for msg in history[cut:]],
            tool_calls_used=[],
            tokens_used=0,
            prompt_tokens=0,
            completion_tokens=0,
            model=used_model,
            handoff_requested=False,
        )

    if is_self_capability_question(request.message):
        reply = capability_reply(request.tools)
        history.append({"role": "assistant", "content": reply})
        for i in range(0, len(reply), 48):
            await emit("token", {"text": reply[i : i + 48]})
        user_indexes = [i for i, msg in enumerate(history) if msg.get("role") == "user"]
        cut = user_indexes[-1] + 1 if user_indexes else 0
        return TurnResult(
            reply=reply,
            appended=[_dump_message(msg) for msg in history[cut:]],
            tool_calls_used=[],
            tokens_used=0,
            prompt_tokens=0,
            completion_tokens=0,
            model=used_model,
            handoff_requested=False,
        )

    lookup = sales_order_lookup(request.message)
    if lookup and "sales_orders" in tools_by_name:
        await emit("tool", {"name": "sales_orders"})
        t0 = time.perf_counter()
        result = await dispatch_tool(
            "sales_orders",
            lookup,
            settings=settings,
            visibility=request.visibility,
            allowed_tools=list(tools_by_name),
        )
        tool_calls_used.append(
            ToolCallUsed(name="sales_orders", args=lookup, latency_ms=int((time.perf_counter() - t0) * 1000))
        )
        call_id = "order_lookup"
        history.append(
            {
                "role": "assistant",
                "content": "",
                "toolCalls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {"name": "sales_orders", "arguments": json.dumps(lookup)},
                    }
                ],
            }
        )
        history.append(
            {
                "role": "tool",
                "toolCallId": call_id,
                "toolName": "sales_orders",
                "content": wrap_tool_result("sales_orders", result.get("payload")),
            }
        )

    catalog_pref = catalog_prefetch(request.message)
    if catalog_pref and "recommend_apps" in tools_by_name:
        await emit("tool", {"name": "recommend_apps"})
        t0 = time.perf_counter()
        result = await dispatch_tool(
            "recommend_apps",
            catalog_pref,
            settings=settings,
            visibility=request.visibility,
            allowed_tools=list(tools_by_name),
        )
        for event in source_events_from_tool("recommend_apps", catalog_pref, result.get("payload")):
            await emit("tool", event)
        tool_calls_used.append(
            ToolCallUsed(
                name="recommend_apps",
                args=catalog_pref,
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )
        )
        call_id = "catalog_prefetch"
        history.append(
            {
                "role": "assistant",
                "content": "",
                "toolCalls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {"name": "recommend_apps", "arguments": json.dumps(catalog_pref)},
                    }
                ],
            }
        )
        history.append(
            {
                "role": "tool",
                "toolCallId": call_id,
                "toolName": "recommend_apps",
                "content": wrap_tool_result("recommend_apps", result.get("payload")),
            }
        )

    # Email / sheet fields / asset codes: Knowledge first (avoid customer_lookup hijack).
    pref = knowledge_prefetch(request.message)
    if request.knowledge_app_id and pref:
        pref = {**pref, "appId": request.knowledge_app_id}
    if pref and "search_knowledge" in tools_by_name and not lookup:
        t0 = time.perf_counter()
        result = await dispatch_tool(
            "search_knowledge",
            pref,
            settings=settings,
            visibility=request.visibility,
            allowed_tools=list(tools_by_name),
        )
        for event in source_events_from_tool("search_knowledge", pref, result.get("payload")):
            await emit("tool", event)
        if knowledge_payload_empty(result.get("payload")):
            # Empty Knowledge is a miss, not an answer. Leaving it in history
            # makes the model stop at "tidak ada" and skip NAV tools.
            knowledge_miss = True
        else:
            tool_calls_used.append(
                ToolCallUsed(
                    name="search_knowledge",
                    args=pref,
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                )
            )
            call_id = "knowledge_prefetch"
            history.append(
                {
                    "role": "assistant",
                    "content": "",
                    "toolCalls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {"name": "search_knowledge", "arguments": json.dumps(pref)},
                        }
                    ],
                }
            )
            history.append(
                {
                    "role": "tool",
                    "toolCallId": call_id,
                    "toolName": "search_knowledge",
                    "content": wrap_tool_result("search_knowledge", result.get("payload")),
                }
            )

    async def _complete(messages: list[dict], tools: list) -> dict:
        nonlocal llm_error, used_model, tokens_used, prompt_tokens, completion_tokens

        async def on_token(piece: str) -> None:
            await emit("token", {"text": piece})

        try:
            completion = await complete_fn(
                settings=settings,
                messages=messages,
                tools=tools,
                model=model,
                timeout_ms=timeout_ms,
                on_token=on_token,
                llm=request.llm,
            )
        except Exception as exc:
            if not fallback or fallback == model:
                llm_error = str(exc)
                raise
            completion = await complete_fn(
                settings=settings,
                messages=messages,
                tools=tools,
                model=fallback,
                timeout_ms=timeout_ms,
                on_token=on_token,
                llm=request.llm,
            )
        usage = completion.get("usage") or {}
        prompt = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
        completion_n = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
        total = int(usage.get("total_tokens") or 0)
        prompt_tokens += prompt
        completion_tokens += completion_n
        tokens_used += total or (prompt + completion_n)
        used_model = completion.get("model") or model
        return completion

    def _answer_nudge() -> str:
        payload = last_knowledge_payload(history)
        if payload and not payload.get("ambiguous") and not payload.get("tutorialAmbiguous"):
            rows = payload.get("data") or []
            if any(isinstance(row, dict) and str(row.get("sourceKind") or "") == "pdf-tutorial" for row in rows):
                return TUTORIAL_ANSWER_NUDGE
        return FINAL_ANSWER_NUDGE

    def _finalize_text(raw: str) -> str:
        cleaned = present_reply(raw or "")
        if looks_like_tool_markup(raw or "") or not cleaned:
            return ""
        cleaned = expand_empty_tool_reply(cleaned, history)
        return append_tutorial_pages(cleaned, last_knowledge_payload(history))

    def _llm_messages() -> list[dict]:
        messages = to_llm_messages(request.system_prompt, window_messages(history, request.memory_window))
        if knowledge_miss and messages:
            messages[0]["content"] = f"{messages[0]['content']}\n\n{KNOWLEDGE_MISS_NOTE}"
        return messages

    async def _ask_final_text() -> str:
        messages = _llm_messages()
        messages.append({"role": "user", "content": _answer_nudge()})
        completion = await _complete(messages, [])
        return _finalize_text(completion.get("content") or "")

    for round_idx in range(request.max_iter):
        messages = _llm_messages()
        # Last round after tools already ran: force a text answer (no more tool calls).
        force_text = round_idx == request.max_iter - 1 and bool(tool_calls_used)
        round_tools = [] if force_text else spec_tools
        if force_text:
            messages.append({"role": "user", "content": _answer_nudge()})
        try:
            completion = await _complete(messages, round_tools)
        except Exception:
            break
        calls = completion.get("toolCalls") or []
        if not calls:
            candidate = _finalize_text(completion.get("content") or "")
            if not candidate and tool_calls_used:
                # Model emitted tool markup as text; keep looping/salvage instead of accepting garbage.
                continue
            needs_tool = (knowledge_miss and should_follow_up_operational(request.message)) or nav_live_product_question(
                request.message
            )
            operational = any(call.name and call.name != "search_knowledge" for call in tool_calls_used)
            if (
                candidate
                and needs_tool
                and claims_empty(candidate)
                and not operational
                and round_idx < request.max_iter - 1
                and not any(msg.get("role") == "user" and msg.get("content") == KNOWLEDGE_MISS_NOTE for msg in history)
            ):
                history.append({"role": "user", "content": KNOWLEDGE_MISS_NOTE})
                continue
            reply = candidate or "Saya tidak menemukan jawaban dari data yang tersedia."
            history.append({"role": "assistant", "content": reply})
            if not streamed:
                for i in range(0, len(reply), 48):
                    await emit("token", {"text": reply[i : i + 48]})
            break
        if force_text:
            # Tools were disabled; ignore phantom structured calls and salvage below.
            continue
        for call in calls:
            fn = call.get("function") or {}
            raw_name = fn.get("name") or call.get("name")
            raw_args = _parse_args(fn.get("arguments") or call.get("arguments"))
            redirected = redirect_live_nav(request.message, raw_args) if raw_name == "midcsi_data_query" else None
            if redirected and redirected[0] in tools_by_name:
                new_name, new_args = redirected
                if isinstance(call.get("function"), dict):
                    call["function"]["name"] = new_name
                    call["function"]["arguments"] = json.dumps(new_args)
                else:
                    call["name"] = new_name
                    call["arguments"] = new_args
        history.append({"role": "assistant", "content": completion.get("content") or "", "toolCalls": calls})
        for call in calls:
            fn = call.get("function") or {}
            name = fn.get("name") or call.get("name")
            args = _parse_args(fn.get("arguments") or call.get("arguments"))
            args.pop("customerId", None)
            if name == "propose_sales_order":
                args = _apply_stated_qty(args, request.message)
            if name == "search_knowledge" and request.knowledge_app_id:
                args["appId"] = request.knowledge_app_id
            t0 = time.perf_counter()
            vis = "public" if name == "search_public_knowledge" else request.visibility
            if name == "midcsi_data_query" and nav_live_product_question(request.message):
                result = {
                    "payload": {
                        "error": "Stok, harga, dan ketersediaan live memakai search_products, product_detail, atau stock_by_location. midcsi_data_query hanya salinan Mongo.",
                        "use": ["search_products", "product_detail", "stock_by_location"],
                    },
                    "handoff": False,
                }
            elif name and name not in tools_by_name:
                result = {"payload": {"error": "Tool tidak diizinkan", "name": name}, "handoff": False}
            else:
                result = await dispatch_tool(
                    name or "",
                    args,
                    settings=settings,
                    visibility=vis,
                    allowed_tools=list(tools_by_name),
                )
            for event in source_events_from_tool(name or "", args, result.get("payload")):
                await emit("tool", event)
            if result.get("handoff"):
                handoff = True
            tool_calls_used.append(
                ToolCallUsed(name=name or "", args=args, latency_ms=int((time.perf_counter() - t0) * 1000))
            )
            history.append(
                {
                    "role": "tool",
                    "toolCallId": call.get("id") or f"call_{len(tool_calls_used)}",
                    "toolName": name,
                    "content": wrap_tool_result(name or "unknown", result.get("payload")),
                }
            )

    if not reply and tool_calls_used and not llm_error:
        # Salvage: model kept requesting tools / dumped markup; one more text-only pass.
        try:
            candidate = await _ask_final_text()
            if candidate:
                reply = candidate
                history.append({"role": "assistant", "content": reply})
                if not streamed:
                    for i in range(0, len(reply), 48):
                        await emit("token", {"text": reply[i : i + 48]})
        except Exception:
            pass

    if not reply and tool_calls_used and not llm_error:
        synthesized = synthesize_reply_from_tools(history)
        if synthesized:
            reply = synthesized
            history.append({"role": "assistant", "content": reply})
            if not streamed:
                for i in range(0, len(reply), 48):
                    await emit("token", {"text": reply[i : i + 48]})

    if not reply:
        reply = "Saya belum bisa menyelesaikan permintaan itu dari data yang tersedia."
        if llm_error:
            reply = "Layanan model sedang tidak bisa menjawab. Silakan coba lagi."
        history.append({"role": "assistant", "content": reply})

    forced_down = unavailable_from_tools(history, request.message)
    if forced_down:
        reply = forced_down
        if history and history[-1].get("role") == "assistant":
            history[-1]["content"] = reply
        else:
            history.append({"role": "assistant", "content": reply})

    action = action_from_messages(history)
    proposed = any(call.name == "propose_sales_order" for call in tool_calls_used)
    if action and proposed:
        reply = "Draf sales order ada di kartu. Periksa lalu tekan Kirim. Belum terkirim ke NAV."
        history[-1]["content"] = reply
    elif action and action.get("kind") == "usage_recap_form":
        reply = "Form rekap ada di kartu. Pilih tanggal dan aplikasi, lalu tekan Siapkan rekap. Hasilnya saya kabari di pesan berikutnya."
        history[-1]["content"] = reply
    elif action and action.get("kind") == "taxsync_form":
        reply = "Form TaxSync ada di kartu. Riwayat dan customer bisa dibuka di sini. Unggah PDF baru setelah Anda menekan Kirim faktur."
        history[-1]["content"] = reply

    user_indexes = [i for i, msg in enumerate(history) if msg.get("role") == "user"]
    cut = user_indexes[-1] + 1 if user_indexes else 0
    appended = [_dump_message(msg) for msg in history[cut:]]
    return TurnResult(
        reply=reply,
        appended=appended,
        tool_calls_used=tool_calls_used,
        tokens_used=tokens_used,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        handoff_requested=handoff,
        model=used_model,
        action=action,
        latency_ms=int((time.perf_counter() - started) * 1000),
        llm_error=llm_error,
    )


