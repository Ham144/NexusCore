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
    _ready = True


@contextmanager
def connect():
    global _pool
    if _pool is None:
        url = get_settings().database_url.strip()
        if not url:
            raise RuntimeError("DATABASE_URL kosong. NexusCore menyimpan data di Postgres.")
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
