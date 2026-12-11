from __future__ import annotations

import json
import re
import time
import uuid
import zipfile
from io import BytesIO
from pathlib import Path

from app.staff_store import connect

UPLOADS = Path(__file__).resolve().parents[1] / "data" / "uploads"


def ensure_tables() -> None:
    with connect():
        return


def _load(value):
    if isinstance(value, (dict, list)):
        return value
    return json.loads(value)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower().strip()).strip("-")[:80]
    return slug or f"doc-{int(time.time())}"


def list_rooms(include_inactive: bool = False) -> list[dict]:
    ensure_tables()
    with connect() as conn:
        rows = conn.execute("SELECT body FROM rooms").fetchall()
    rooms = [_load(row["body"]) for row in rows]
    if not include_inactive:
        rooms = [room for room in rooms if room.get("active") is not False]
    rooms.sort(key=lambda room: (room.get("sortOrder") or 0, str(room.get("title") or "")))
    return rooms


def save_room(body: dict, room_id: str | None = None) -> dict:
    ensure_tables()
    title = str(body.get("title") or "").strip()
    if not title:
        raise ValueError("title wajib")
    kind = "room" if body.get("kind") == "room" else "app"
    url = str(body.get("url") or "").strip()
    if kind == "app" and not url:
        raise ValueError("title dan url wajib")
    new_id = slugify(body.get("id") or room_id or title)
    room = {
        "id": new_id,
        "title": title,
        "description": str(body.get("description") or ""),
        "kind": kind,
        "url": "" if kind == "room" else url,
        "iconUrl": body.get("iconUrl") or None,
        "keywords": body.get("keywords") if isinstance(body.get("keywords"), list) else [],
        "limitations": body.get("limitations") if isinstance(body.get("limitations"), list) else [],
        "capabilities": body.get("capabilities") if isinstance(body.get("capabilities"), list) else [],
        "authRequired": False if kind == "room" else body.get("authRequired") is not False,
        "sortOrder": int(body.get("sortOrder") or 0),
        "active": body.get("active") is not False,
    }
    now = int(time.time())
    with connect() as conn:
        if room_id and room_id != new_id:
            conn.execute("DELETE FROM rooms WHERE id = %s", (room_id,))
        conn.execute(
            """
            INSERT INTO rooms (id, body, updated_at)
            VALUES (%s, %s::jsonb, to_timestamp(%s))
            ON CONFLICT (id) DO UPDATE SET body = excluded.body, updated_at = excluded.updated_at
            """,
            (new_id, json.dumps(room, ensure_ascii=False), now),
        )
        conn.commit()
    return room


def delete_room(room_id: str) -> bool:
    ensure_tables()
    with connect() as conn:
        cur = conn.execute("DELETE FROM rooms WHERE id = %s", (room_id,))
        conn.commit()
        return cur.rowcount > 0


def list_docs(app_id: str = "", search: str = "") -> list[dict]:
    ensure_tables()
    with connect() as conn:
        rows = conn.execute("SELECT body FROM knowledge_docs ORDER BY updated_at DESC").fetchall()
    docs = [_load(row["body"]) for row in rows]
    if app_id:
        docs = [doc for doc in docs if doc.get("appId") == app_id or app_id in (doc.get("tags") or [])]
    if search:
        needle = search.lower()
        docs = [
            doc
            for doc in docs
            if needle in f"{doc.get('title','')} {doc.get('summary','')} {doc.get('content','')}".lower()
        ]
    return docs


def get_doc(doc_id: str) -> dict | None:
    ensure_tables()
    with connect() as conn:
        row = conn.execute("SELECT body FROM knowledge_docs WHERE id = %s OR slug = %s", (doc_id, doc_id)).fetchone()
    return _load(row["body"]) if row else None


def save_doc(body: dict, doc_id: str | None = None) -> tuple[dict, bool]:
    ensure_tables()
    title = str(body.get("title") or "").strip()
    if not title:
        raise ValueError("Judul wajib")
    content = str(body.get("content") or "")
    if not content.strip():
        raise ValueError("Isi wajib")
    app_id = str(body.get("appId") or "").strip()
    now = int(time.time())
    replaced = False
    with connect() as conn:
        current = None
        if doc_id:
            row = conn.execute("SELECT id, body FROM knowledge_docs WHERE id = %s", (doc_id,)).fetchone()
            current = _load(row["body"]) if row else None
        if current is None:
            same = conn.execute(
                "SELECT id, body FROM knowledge_docs WHERE lower(title) = lower(%s)",
                (title,),
            ).fetchone()
            if same:
                current = _load(same["body"])
                replaced = True
        doc = {
            **(current or {}),
            "docType": "technical" if body.get("docType") == "technical" else "howto",
            "title": title,
            "summary": str(body.get("summary") or ""),
            "content": content,
            "coverImage": body.get("coverImage") or None,
            "appId": app_id or None,
            "appTitle": body.get("appTitle") or None,
            "appUrl": body.get("appUrl") or None,
            "tags": [app_id] if app_id else (body.get("tags") if isinstance(body.get("tags"), list) else []),
            "visibility": "public" if body.get("visibility") == "public" else "internal",
            "updatedAt": now,
        }
        if current:
            doc["_id"] = current["_id"]
            doc["slug"] = current.get("slug") or slugify(title)
        else:
            doc["_id"] = uuid.uuid4().hex
            doc["slug"] = f"{doc['docType']}-{slugify(title)}-{now:x}"
        conn.execute(
            """
            INSERT INTO knowledge_docs (id, slug, title, app_id, body, updated_at)
            VALUES (%s, %s, %s, %s, %s::jsonb, to_timestamp(%s))
            ON CONFLICT(id) DO UPDATE SET
              slug = excluded.slug, title = excluded.title, app_id = excluded.app_id,
              body = excluded.body, updated_at = excluded.updated_at
            """,
            (doc["_id"], doc["slug"], title, app_id, json.dumps(doc, ensure_ascii=False), now),
        )
        conn.commit()
    return doc, replaced


def delete_doc(doc_id: str) -> dict | None:
    ensure_tables()
    with connect() as conn:
        row = conn.execute("SELECT body FROM knowledge_docs WHERE id = %s", (doc_id,)).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM knowledge_docs WHERE id = %s", (doc_id,))
        conn.commit()
    return _load(row["body"])


def draft_from_upload(name: str, raw: bytes) -> dict:
    lower = name.lower()
    if lower.endswith(".docx"):
        text = _docx_text(raw)
    elif lower.endswith(".pdf"):
        raise ValueError("PDF belum dibaca di NexusCore. Simpan sebagai .txt, .md, atau .docx.")
    else:
        text = raw.decode("utf-8", errors="replace")
    text = text.strip()
    if not text:
        raise ValueError("Berkas kosong")
    title = Path(name).stem.replace("_", " ").strip() or "Catatan"
    return {
        "title": title[:140],
        "summary": "",
        "content": text[:80000],
        "docType": "howto",
    }


def _docx_text(raw: bytes) -> str:
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
    text = re.sub(r"</w:p>", "\n", xml)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
