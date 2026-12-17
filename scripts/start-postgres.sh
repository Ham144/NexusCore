#!/usr/bin/env bash
# User-space Postgres for NexusCore on 127.0.0.1:5433 (no sudo).
# Matches DATABASE_URL in backend-nexuscore/.env
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PGDATA="${PGDATA:-$ROOT/data/postgres}"
PORT="${POSTGRES_PORT:-5433}"
BIN="${POSTGRES_BIN:-/usr/lib/postgresql/14/bin}"
ENV_FILE="$ROOT/backend-nexuscore/.env"

mkdir -p "$PGDATA"
if [[ ! -f "$PGDATA/PG_VERSION" ]]; then
  "$BIN/initdb" -D "$PGDATA" --auth-local=trust --auth-host=md5 --encoding=UTF8 --locale=C.UTF-8
fi

# listen localhost only; socket in PGDATA (user cannot write /var/run/postgresql)
touch "$PGDATA/postgresql.conf"
grep -q "^listen_addresses" "$PGDATA/postgresql.conf" || echo "listen_addresses = '127.0.0.1'" >> "$PGDATA/postgresql.conf"
grep -q "^port =" "$PGDATA/postgresql.conf" || echo "port = ${PORT}" >> "$PGDATA/postgresql.conf"
grep -q "^unix_socket_directories" "$PGDATA/postgresql.conf" || echo "unix_socket_directories = '${PGDATA}'" >> "$PGDATA/postgresql.conf"

if ! "$BIN/pg_isready" -h 127.0.0.1 -p "$PORT" >/dev/null 2>&1; then
  "$BIN/pg_ctl" -D "$PGDATA" -l "$PGDATA/postgres.log" start
fi
"$BIN/pg_isready" -h 127.0.0.1 -p "$PORT"

if [[ -f "$ENV_FILE" ]]; then
  ROOT="$ROOT" ENV_FILE="$ENV_FILE" PORT="$PORT" PGDATA="$PGDATA" PGUSER="${USER:-ham}" \
    "$ROOT/backend-nexuscore/.venv/bin/python" - <<'PY'
import os
from pathlib import Path
from urllib.parse import unquote, urlparse
import psycopg
from psycopg import sql

url = ""
for line in Path(os.environ["ENV_FILE"]).read_text().splitlines():
    if line.startswith("DATABASE_URL="):
        url = line.split("=", 1)[1].strip().strip('"').strip("'")
        break
if not url:
    raise SystemExit("DATABASE_URL kosong di .env")
u = urlparse(url)
user = unquote(u.username or "nexuscore")
password = unquote(u.password or "")
db = (u.path or "/nexuscore").lstrip("/") or "nexuscore"
port = int(os.environ["PORT"])
pgdata = os.environ["PGDATA"]
pguser = os.environ["PGUSER"]

with psycopg.connect(dbname="postgres", user=pguser, host=pgdata, port=port, autocommit=True) as conn:
    exists = conn.execute("select 1 from pg_roles where rolname = %s", (user,)).fetchone()
    if not exists:
        conn.execute(sql.SQL("create role {} login password {}").format(sql.Identifier(user), sql.Literal(password)))
    else:
        conn.execute(sql.SQL("alter role {} login password {}").format(sql.Identifier(user), sql.Literal(password)))
    db_exists = conn.execute("select 1 from pg_database where datname = %s", (db,)).fetchone()
    if not db_exists:
        conn.execute(sql.SQL("create database {} owner {}").format(sql.Identifier(db), sql.Identifier(user)))
print(f"role/db siap: {user}@{port}/{db}")
PY
fi
