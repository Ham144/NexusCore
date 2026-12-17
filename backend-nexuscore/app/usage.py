from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.db import connect

JAKARTA = ZoneInfo("Asia/Jakarta")
RANGES = {
    "24h": (timedelta(hours=24), "hour"),
    "7d": (timedelta(days=7), "day"),
    "30d": (timedelta(days=30), "day"),
}


def _json(value):
    if isinstance(value, (dict, list)):
        return value
    return json.loads(value or "null")


def _int(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _staff_pk(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def record_usage(
    *,
    staff: dict | None = None,
    session_id: str = "",
    kind: str,
    model: str = "",
    model_mode: str = "",
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    tools: list[str] | None = None,
    latency_ms: int = 0,
    ok: bool = True,
) -> None:
    names = [str(name).strip() for name in (tools or []) if str(name).strip()]
    prompt = _int(prompt_tokens)
    completion = _int(completion_tokens)
    total = _int(total_tokens) or (prompt + completion)
    staff = staff or {}
    try:
        with connect() as conn:
            conn.execute(
                """
                insert into ai_usage (
                  staff_id, username, session_id, kind, model, model_mode,
                  prompt_tokens, completion_tokens, total_tokens, tool_calls, tools,
                  latency_ms, ok
                ) values (
                  %s, %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s::jsonb,
                  %s, %s
                )
                """,
                (
                    _staff_pk(staff.get("_id")),
                    str(staff.get("username") or "")[:80],
                    str(session_id or "")[:80],
                    str(kind or "chat")[:40],
                    str(model or "")[:80],
                    str(model_mode or "")[:20],
                    prompt,
                    completion,
                    total,
                    len(names),
                    json.dumps(names, ensure_ascii=False),
                    _int(latency_ms),
                    bool(ok),
                ),
            )
    except Exception:
        return


def backfill_session_usage(conn) -> None:
    n = conn.execute("select count(*) as n from ai_usage").fetchone()["n"]
    if n:
        return
    rows = conn.execute(
        """
        select s.id, s.staff_id, st.username, s.model_mode, s.messages, s.updated_at
        from sessions s
        join staff st on st.id = s.staff_id
        """
    ).fetchall()
    for row in rows:
        messages = _json(row["messages"])
        if not isinstance(messages, list):
            continue
        turns = [item for item in messages if isinstance(item, dict) and item.get("role") == "user"]
        if not turns:
            continue
        when = row["updated_at"]
        for _ in turns:
            conn.execute(
                """
                insert into ai_usage (
                  staff_id, username, session_id, kind, model_mode, created_at
                ) values (%s, %s, %s, 'chat_history', %s, %s)
                """,
                (
                    row["staff_id"],
                    row["username"] or "",
                    str(row["id"]),
                    row["model_mode"] or "pas",
                    when,
                ),
            )


def _range(name: str) -> tuple[timedelta, str]:
    return RANGES.get(name, RANGES["7d"])


def _delta(current: int, previous: int) -> dict[str, Any]:
    change = current - previous
    pct = None if previous == 0 else round((change / previous) * 100, 1)
    if change > 0:
        direction = "up"
    elif change < 0:
        direction = "down"
    else:
        direction = "flat"
    return {"current": current, "previous": previous, "change": change, "pct": pct, "direction": direction}


def _bucket_key(value: datetime, grain: str) -> str:
    local = value.astimezone(JAKARTA) if value.tzinfo else value.replace(tzinfo=timezone.utc).astimezone(JAKARTA)
    if grain == "hour":
        return local.strftime("%Y-%m-%d %H:00")
    return local.strftime("%Y-%m-%d")


def _empty_buckets(start: datetime, end: datetime, grain: str) -> list[str]:
    cursor = start.astimezone(JAKARTA)
    stop = end.astimezone(JAKARTA)
    if grain == "hour":
        cursor = cursor.replace(minute=0, second=0, microsecond=0)
        step = timedelta(hours=1)
        fmt = "%Y-%m-%d %H:00"
    else:
        cursor = cursor.replace(hour=0, minute=0, second=0, microsecond=0)
        step = timedelta(days=1)
        fmt = "%Y-%m-%d"
    keys = []
    while cursor <= stop:
        keys.append(cursor.strftime(fmt))
        cursor += step
    return keys


def usage_dashboard(staff: dict, range_id: str = "7d") -> dict:
    window, grain = _range(range_id)
    now = datetime.now(timezone.utc)
    start = now - window
    prev_start = start - window
    it = staff.get("description") == "IT"
    staff_pk = None if it else _staff_pk(staff.get("_id"))
    params: list[Any] = [prev_start]
    staff_sql = ""
    if staff_pk is not None:
        staff_sql = " and staff_id = %s"
        params.append(staff_pk)
    with connect() as conn:
        rows = conn.execute(
            f"""
            select staff_id, username, session_id, kind, model, model_mode,
                   prompt_tokens, completion_tokens, total_tokens, tool_calls, tools,
                   latency_ms, ok, created_at
            from ai_usage
            where created_at >= %s{staff_sql}
            order by created_at
            """,
            params,
        ).fetchall()

    current = [row for row in rows if row["created_at"] >= start]
    previous = [row for row in rows if prev_start <= row["created_at"] < start]

    def totals(items: list) -> dict:
        chats = [row for row in items if row["kind"] in {"chat", "chat_history"}]
        searches = [row for row in items if row["kind"] == "knowledge_search"]
        tokens = sum(_int(row["total_tokens"]) for row in items)
        tools = sum(_int(row["tool_calls"]) for row in items)
        staff_ids = {row["staff_id"] for row in chats if row["staff_id"] is not None}
        sessions = {row["session_id"] for row in chats if row["session_id"]}
        failed = sum(1 for row in chats if not row["ok"])
        latency = [ _int(row["latency_ms"]) for row in chats if _int(row["latency_ms"]) ]
        return {
            "turns": len(chats),
            "tokens": tokens,
            "promptTokens": sum(_int(row["prompt_tokens"]) for row in items),
            "completionTokens": sum(_int(row["completion_tokens"]) for row in items),
            "toolCalls": tools,
            "knowledgeSearches": len(searches),
            "staff": len(staff_ids),
            "sessions": len(sessions),
            "failedTurns": failed,
            "avgLatencyMs": int(sum(latency) / len(latency)) if latency else 0,
        }

    now_totals = totals(current)
    prev_totals = totals(previous)
    hours = max(window.total_seconds() / 3600, 1)
    days = max(window.total_seconds() / 86400, 1 / 24)
    frequency = {
        "turnsPerHour": round(now_totals["turns"] / hours, 2),
        "turnsPerDay": round(now_totals["turns"] / days, 2),
        "tokensPerTurn": round(now_totals["tokens"] / now_totals["turns"], 1) if now_totals["turns"] else 0,
    }

    keys = _empty_buckets(start, now, grain)
    series_map = {
        key: {"t": key, "turns": 0, "tokens": 0, "toolCalls": 0, "knowledgeSearches": 0, "failedTurns": 0}
        for key in keys
    }
    hour_counts = {hour: 0 for hour in range(24)}
    for row in current:
        key = _bucket_key(row["created_at"], grain)
        slot = series_map.get(key)
        if slot is None:
            slot = {"t": key, "turns": 0, "tokens": 0, "toolCalls": 0, "knowledgeSearches": 0, "failedTurns": 0}
            series_map[key] = slot
        slot["tokens"] += _int(row["total_tokens"])
        slot["toolCalls"] += _int(row["tool_calls"])
        if row["kind"] in {"chat", "chat_history"}:
            slot["turns"] += 1
            if not row["ok"]:
                slot["failedTurns"] += 1
            local = row["created_at"].astimezone(JAKARTA)
            hour_counts[local.hour] += 1
        if row["kind"] == "knowledge_search":
            slot["knowledgeSearches"] += 1

    models: dict[str, dict] = {}
    tools: dict[str, dict] = {}
    people: dict[str, dict] = {}
    for row in current:
        if row["kind"] in {"chat", "chat_history"}:
            model = row["model"] or row["model_mode"] or "tidak tercatat"
            models.setdefault(model, {"name": model, "turns": 0, "tokens": 0})
            models[model]["turns"] += 1
            models[model]["tokens"] += _int(row["total_tokens"])
            name = row["username"] or "tanpa nama"
            people.setdefault(name, {"username": name, "turns": 0, "tokens": 0, "toolCalls": 0})
            people[name]["turns"] += 1
            people[name]["tokens"] += _int(row["total_tokens"])
            people[name]["toolCalls"] += _int(row["tool_calls"])
        names = _json(row["tools"])
        if isinstance(names, list):
            for name in names:
                label = str(name or "").strip()
                if not label:
                    continue
                tools.setdefault(label, {"name": label, "calls": 0})
                tools[label]["calls"] += 1

    series = [series_map[key] for key in keys] if keys else list(series_map.values())
    peak = max(series, key=lambda row: row["turns"], default=None)
    return {
        "range": range_id if range_id in RANGES else "7d",
        "grain": grain,
        "timezone": "Asia/Jakarta",
        "scope": "all" if it else "self",
        "from": start.isoformat(),
        "to": now.isoformat(),
        "totals": now_totals,
        "previous": prev_totals,
        "deltas": {
            "turns": _delta(now_totals["turns"], prev_totals["turns"]),
            "tokens": _delta(now_totals["tokens"], prev_totals["tokens"]),
            "toolCalls": _delta(now_totals["toolCalls"], prev_totals["toolCalls"]),
            "knowledgeSearches": _delta(now_totals["knowledgeSearches"], prev_totals["knowledgeSearches"]),
            "staff": _delta(now_totals["staff"], prev_totals["staff"]),
        },
        "frequency": frequency,
        "series": series,
        "hours": [{"hour": hour, "turns": hour_counts[hour]} for hour in range(24)],
        "peak": peak,
        "models": sorted(models.values(), key=lambda row: (-row["turns"], row["name"])),
        "tools": sorted(tools.values(), key=lambda row: (-row["calls"], row["name"])),
        "staff": sorted(people.values(), key=lambda row: (-row["turns"], row["username"])) if it else [],
        "historyNote": "Giliran lama diambil dari sesi yang sudah ada. Token mulai tercatat setelah dashboard ini aktif.",
    }
