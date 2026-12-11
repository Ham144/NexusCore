#!/usr/bin/env bash
# Bukti di skrip: deploy chatbot tidak pm2 restart backend / rsync /home/ham/midcsi.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
fail=0

check_absent() {
  local file="$1"
  local pattern="$2"
  if grep -E "$pattern" "$file" >/dev/null 2>&1; then
    echo "❌ $file mengandung: $pattern"
    fail=1
  else
    echo "✅ $file tidak $pattern"
  fi
}

check_present() {
  local file="$1"
  local pattern="$2"
  if grep -E "$pattern" "$file" >/dev/null 2>&1; then
    echo "✅ $file punya $pattern"
  else
    echo "❌ $file tidak punya $pattern"
    fail=1
  fi
}

check_absent "$ROOT/scripts/deploy_ai.sh" "pm2 restart backend"
# Komentar boleh menyebut path Hub; rsync/ssh ke folder itu yang dilarang.
if grep -E '^[^#]*(/home/ham/midcsi)' "$ROOT/scripts/deploy_ai.sh" >/dev/null; then
  echo "❌ deploy_ai.sh merujuk /home/ham/midcsi di perintah"
  fail=1
else
  echo "✅ deploy_ai.sh tidak rsync/ssh /home/ham/midcsi"
fi
check_present "$ROOT/scripts/deploy_ai.sh" "pm2 start .*ai-service|--name ai-service"
check_present "$ROOT/backend-midsci/deploy_backend.sh" "Tidak merestart Python"
check_absent "$ROOT/backend-midsci/deploy_backend.sh" "ai-service"
check_absent "$ROOT/backend-midsci/deploy_backend.sh" "backend-nexuscore"

if [ "$fail" -ne 0 ]; then
  exit 1
fi
echo "isolasi deploy: lulus"
