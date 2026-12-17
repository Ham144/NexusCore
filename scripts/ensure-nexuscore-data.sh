#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PGDATA="$ROOT/data/postgres"
PGCTL="/usr/lib/postgresql/14/bin/pg_ctl"
PG_ISREADY="/usr/lib/postgresql/14/bin/pg_isready"
PG_LOG="$PGDATA/postgres.log"

if ! "$PG_ISREADY" -h 127.0.0.1 -p 5433 >/dev/null 2>&1; then
  if [[ ! -f "$PGDATA/PG_VERSION" ]]; then
    echo "Postgres data directory missing: $PGDATA" >&2
    exit 1
  fi
  "$PGCTL" -D "$PGDATA" -l "$PG_LOG" start
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if "$PG_ISREADY" -h 127.0.0.1 -p 5433 >/dev/null 2>&1; then
      break
    fi
    sleep 0.4
  done
  if ! "$PG_ISREADY" -h 127.0.0.1 -p 5433 >/dev/null 2>&1; then
    echo "Postgres gagal start di :5433; lihat $PG_LOG" >&2
    exit 1
  fi
fi

"$ROOT/scripts/start-qdrant.sh"
