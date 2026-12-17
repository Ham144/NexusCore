from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings

_pool: ConnectionPool | None = None
_ready = False

SCHEMA = """
create table if not exists staff (
  id bigint generated always as identity primary key,
  username text not null unique,
  display_name text,
  description text not null default '',
  mail text not null default '',
  office text not null default '',
  refresh_token text
);
create unique index if not exists staff_refresh_token_key
  on staff (refresh_token) where refresh_token is not null;

create table if not exists sessions (
  id bigint generated always as identity primary key,
  staff_id bigint not null references staff (id) on delete cascade,
  title text,
  model_mode text,
  messages jsonb not null default '[]'::jsonb,
  updated_at timestamptz not null default now()
);
create index if not exists sessions_staff_updated_idx
  on sessions (staff_id, updated_at desc);

create table if not exists rooms (
  id text primary key,
  body jsonb not null,
  updated_at timestamptz not null default now()
);

create table if not exists room_tombstones (
  id text primary key,
  deleted_at timestamptz not null default now()
);

create table if not exists knowledge_docs (
  id text primary key,
  slug text unique,
  title text,
  app_id text,
  body jsonb not null,
  updated_at timestamptz not null default now()
);
create index if not exists knowledge_docs_app_idx on knowledge_docs (app_id);

create table if not exists feedback (
  id text primary key,
  body jsonb not null,
  status text not null,
  created_at timestamptz not null default now()
);
create index if not exists feedback_status_created_idx
  on feedback (status, created_at desc);

create table if not exists app_setting (
  key text primary key,
  value jsonb not null
);

create table if not exists ai_usage (
  id bigint generated always as identity primary key,
  staff_id bigint references staff (id) on delete set null,
  username text not null default '',
  session_id text not null default '',
  kind text not null,
  model text not null default '',
  model_mode text not null default '',
  prompt_tokens integer not null default 0,
  completion_tokens integer not null default 0,
  total_tokens integer not null default 0,
  tool_calls integer not null default 0,
  tools jsonb not null default '[]'::jsonb,
  latency_ms integer not null default 0,
  ok boolean not null default true,
  created_at timestamptz not null default now()
);
create index if not exists ai_usage_created_idx on ai_usage (created_at desc);
create index if not exists ai_usage_staff_created_idx on ai_usage (staff_id, created_at desc);
create index if not exists ai_usage_kind_created_idx on ai_usage (kind, created_at desc);
"""


def reset_pool() -> None:
    global _pool, _ready
    if _pool is not None:
        _pool.close()
    _pool = None
    _ready = False


def _legacy_rooms(conn) -> None:
    name = conn.execute("select current_database() as name").fetchone()["name"]
    if name != "nexuscore":
        return
    if conn.execute("select count(*) as n from rooms").fetchone()["n"]:
        return
    path = Path(__file__).resolve().parents[1] / "data" / "staff.sqlite"
    if not path.is_file():
        return
    source = sqlite3.connect(path)
    source.row_factory = sqlite3.Row
    try:
        rows = source.execute("select id, body, updated_at from rooms").fetchall()
    except sqlite3.Error:
        rows = []
    finally:
        source.close()
    for row in rows:
        conn.execute(
            """
            insert into rooms (id, body, updated_at)
            values (%s, %s::jsonb, to_timestamp(%s))
            on conflict (id) do nothing
            """,
            (row["id"], row["body"], row["updated_at"]),
        )


def _ensure(conn) -> None:
    global _ready
    if _ready:
        return
    conn.execute(SCHEMA)
    _legacy_rooms(conn)
    from app.usage import backfill_session_usage

    backfill_session_usage(conn)
    _ready = True


@contextmanager
def connect():
    global _pool
    if _pool is None:
        url = get_settings().database_url.strip()
        if not url:
            raise RuntimeError("DATABASE_URL kosong. CSI BOT menyimpan data di Postgres.")
        _pool = ConnectionPool(
            url,
            min_size=1,
            max_size=10,
            kwargs={"row_factory": dict_row},
            open=True,
        )
    with _pool.connection() as conn:
        _ensure(conn)
        yield conn
