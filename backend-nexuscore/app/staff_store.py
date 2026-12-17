from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone

from app.db import connect


def _epoch(value) -> int:
    if hasattr(value, "timestamp"):
        return int(value.timestamp())
    return int(value or 0)


def _when(epoch: int | None = None) -> datetime:
    return datetime.fromtimestamp(epoch if epoch is not None else time.time(), tz=timezone.utc)


def _json(value):
    if isinstance(value, (dict, list)):
        return value
    return json.loads(value or "null")


def _staff_id(value: str) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def upsert_staff(profile: dict) -> dict:
    username = str(profile["username"]).lower()
    with connect() as conn:
        row = conn.execute("select * from staff where username = %s", (username,)).fetchone()
        if row:
            conn.execute(
                """
                update staff
                set display_name = %s, description = %s, mail = %s, office = %s
                where username = %s
                """,
                (
                    profile.get("displayName") or row["display_name"],
                    profile.get("description") or "",
                    profile.get("mail") or "",
                    profile.get("office") or "",
                    username,
                ),
            )
            fresh = conn.execute("select * from staff where username = %s", (username,)).fetchone()
        else:
            fresh = conn.execute(
                """
                insert into staff (username, display_name, description, mail, office)
                values (%s, %s, %s, %s, %s)
                returning *
                """,
                (
                    username,
                    profile.get("displayName") or username,
                    profile.get("description") or "",
                    profile.get("mail") or "",
                    profile.get("office") or "",
                ),
            ).fetchone()
    return _staff(fresh)


def set_refresh(staff_id: str, token: str) -> None:
    staff_pk = _staff_id(staff_id)
    if staff_pk is None:
        return
    with connect() as conn:
        conn.execute("update staff set refresh_token = %s where id = %s", (token, staff_pk))


def staff_by_id(staff_id: str) -> dict | None:
    staff_pk = _staff_id(staff_id)
    if staff_pk is None:
        return None
    with connect() as conn:
        row = conn.execute("select * from staff where id = %s", (staff_pk,)).fetchone()
    return _staff(row) if row else None


def staff_by_refresh(token: str) -> dict | None:
    if not token:
        return None
    with connect() as conn:
        row = conn.execute("select * from staff where refresh_token = %s", (token,)).fetchone()
    return _staff(row) if row else None


def save_session(staff_id: str, session_id: str | None, title: str, mode: str, messages: list) -> str:
    staff_pk = _staff_id(staff_id)
    if staff_pk is None:
        raise ValueError("staff tidak dikenal")
    now = _when()
    payload = json.dumps(messages, ensure_ascii=False)
    sid = _staff_id(session_id) if session_id else None
    with connect() as conn:
        existing = None
        if sid is not None:
            existing = conn.execute(
                "select id from sessions where id = %s and staff_id = %s",
                (sid, staff_pk),
            ).fetchone()
        if existing:
            conn.execute(
                """
                update sessions
                set title = %s, model_mode = %s, messages = %s::jsonb, updated_at = %s
                where id = %s and staff_id = %s
                """,
                (title, mode, payload, now, sid, staff_pk),
            )
            return str(sid)
        row = conn.execute(
            """
            insert into sessions (staff_id, title, model_mode, messages, updated_at)
            values (%s, %s, %s, %s::jsonb, %s)
            returning id
            """,
            (staff_pk, title, mode, payload, now),
        ).fetchone()
    return str(row["id"])


def list_sessions(staff_id: str) -> list[dict]:
    staff_pk = _staff_id(staff_id)
    if staff_pk is None:
        return []
    with connect() as conn:
        rows = conn.execute(
            """
            select id, title, updated_at from sessions
            where staff_id = %s
            order by updated_at desc
            limit 40
            """,
            (staff_pk,),
        ).fetchall()
    return [
        {"sessionId": str(row["id"]), "title": row["title"] or "Percakapan", "updatedAt": _epoch(row["updated_at"])}
        for row in rows
    ]


def append_session_message(staff_id: str, session_id: str, message: dict) -> dict | None:
    row = get_session(staff_id, session_id)
    if not row:
        return None
    messages = list(row["messages"])
    messages.append(message)
    save_session(staff_id, row["sessionId"], row["title"], row["modelMode"], messages)
    return get_session(staff_id, session_id)


def get_session(staff_id: str, session_id: str) -> dict | None:
    staff_pk = _staff_id(staff_id)
    sid = _staff_id(session_id)
    if staff_pk is None or sid is None:
        return None
    with connect() as conn:
        row = conn.execute(
            "select * from sessions where id = %s and staff_id = %s",
            (sid, staff_pk),
        ).fetchone()
    if not row:
        return None
    messages = _json(row["messages"])
    return {
        "sessionId": str(row["id"]),
        "title": row["title"] or "Percakapan",
        "modelMode": row["model_mode"] or "pas",
        "messages": messages if isinstance(messages, list) else [],
    }


def get_tenant() -> dict:
    with connect() as conn:
        row = conn.execute("select value from app_setting where key = 'tenant'").fetchone()
    if not row:
        return {"llm": {}}
    value = _json(row["value"])
    return value if isinstance(value, dict) else {"llm": {}}


def save_tenant_llm(llm: dict) -> dict:
    current = get_tenant()
    stored = dict(current.get("llm") or {})
    if "baseUrl" in llm:
        stored["baseUrl"] = str(llm.get("baseUrl") or "")
    if "model" in llm:
        stored["model"] = str(llm.get("model") or "")
    if llm.get("apiKey") == "":
        stored.pop("apiKey", None)
    elif llm.get("apiKey"):
        stored["apiKey"] = str(llm["apiKey"])
    current["llm"] = stored
    with connect() as conn:
        conn.execute(
            """
            insert into app_setting (key, value) values ('tenant', %s::jsonb)
            on conflict (key) do update set value = excluded.value
            """,
            (json.dumps(current),),
        )
    return current


def public_tenant(settings_model: str, has_env_key: bool) -> dict:
    llm = dict(get_tenant().get("llm") or {})
    key = str(llm.get("apiKey") or "")
    model = llm.get("model") or settings_model
    return {
        "llm": {"baseUrl": llm.get("baseUrl") or "", "model": llm.get("model") or "", "hasApiKey": bool(key)},
        "effective": {"ok": True, "model": model, "hasApiKey": bool(key) or has_env_key},
        "effectiveModes": {"pas": {"ok": True, "model": model, "hasApiKey": bool(key) or has_env_key}},
    }


def llm_override(settings_model: str) -> dict | None:
    llm = dict(get_tenant().get("llm") or {})
    if not (llm.get("baseUrl") or llm.get("model") or llm.get("apiKey")):
        return None
    return {
        "baseUrl": llm.get("baseUrl") or "",
        "model": llm.get("model") or settings_model,
        "apiKey": llm.get("apiKey") or "",
    }


def add_feedback(staff: dict, body: dict) -> dict:
    row = {
        "_id": uuid.uuid4().hex,
        "sessionId": str(body.get("sessionId") or "")[:80],
        "userId": staff["_id"],
        "username": staff.get("username") or "",
        "question": str(body.get("question") or "")[:4000],
        "reply": str(body.get("reply") or "")[:8000],
        "note": str(body.get("note") or "")[:2000],
        "sources": body.get("sources") if isinstance(body.get("sources"), list) else [],
        "status": "open",
        "createdAt": int(time.time() * 1000),
    }
    with connect() as conn:
        conn.execute(
            """
            insert into feedback (id, body, status, created_at)
            values (%s, %s::jsonb, 'open', to_timestamp(%s))
            """,
            (row["_id"], json.dumps(row), row["createdAt"] / 1000),
        )
    return row


def list_feedback(status: str) -> list[dict]:
    with connect() as conn:
        if status == "all":
            rows = conn.execute(
                "select body from feedback order by created_at desc limit 100"
            ).fetchall()
        else:
            rows = conn.execute(
                "select body from feedback where status = %s order by created_at desc limit 100",
                ("reviewed" if status == "reviewed" else "open",),
            ).fetchall()
    return [_json(row["body"]) for row in rows]


def mark_feedback(feedback_id: str, status: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("select body from feedback where id = %s", (feedback_id,)).fetchone()
        if not row:
            return None
        body = _json(row["body"])
        body["status"] = "reviewed" if status == "reviewed" else "open"
        conn.execute(
            "update feedback set body = %s::jsonb, status = %s where id = %s",
            (json.dumps(body), body["status"], feedback_id),
        )
    return body


def _staff(row) -> dict:
    return {
        "_id": str(row["id"]),
        "username": row["username"],
        "name": row["display_name"] or row["username"],
        "description": row["description"] or "",
        "mail": row["mail"] or "",
        "office": row["office"] or "",
        "org": "nexus",
    }
