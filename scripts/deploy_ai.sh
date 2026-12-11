#!/bin/bash
# Deploy NexusCore (Python + UI chat + Qdrant) ke AI_HOST.
# Tidak SSH ke /home/ham/midcsi dan tidak restart pm2 backend.
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
FRONTEND_DIR="$REPO_ROOT/frontend-nexuscore"
PYTHON_DIR="$REPO_ROOT/backend-nexuscore"
AI_HOST="${AI_HOST:?Set AI_HOST (IP atau hostname mesin NexusCore)}"
SSH_USER="${SSH_USER:-ham}"
REMOTE_DIR="${REMOTE_DIR:-/home/ham/nexuscore}"

if [ -z "$SSHPASS" ]; then
  read -s -p "Password SSH $SSH_USER@$AI_HOST: " SSHPASS
  echo ""
  export SSHPASS
fi

echo "0. Build UI NexusCore → dist"
cd "$FRONTEND_DIR"
if [ ! -x ./node_modules/.bin/vite ]; then
  CI=true pnpm install
fi
./node_modules/.bin/vite build

echo "1. Rsync ke $AI_HOST:$REMOTE_DIR (bukan folder midcsi)"
sshpass -e ssh -o StrictHostKeyChecking=no "$SSH_USER@$AI_HOST" \
  "mkdir -p $REMOTE_DIR/scripts $REMOTE_DIR/infra/qdrant $REMOTE_DIR/data/qdrant/storage $REMOTE_DIR/frontend/dist"

RSYNC_SSH="ssh -o StrictHostKeyChecking=no"
sshpass -e rsync -azP --delete \
  --filter 'P .env' --filter 'P .env.*' --filter 'P .venv' \
  --exclude .venv --exclude .env --exclude .env.* --exclude __pycache__ --exclude .pytest_cache \
  -e "$RSYNC_SSH" \
  "$PYTHON_DIR/" \
  "$SSH_USER@$AI_HOST:$REMOTE_DIR/backend-nexuscore/"

sshpass -e rsync -azP --delete -e "$RSYNC_SSH" \
  "$FRONTEND_DIR/dist/" \
  "$SSH_USER@$AI_HOST:$REMOTE_DIR/frontend/dist/"

sshpass -e rsync -azP -e "$RSYNC_SSH" \
  "$REPO_ROOT/scripts/start-qdrant.sh" \
  "$REPO_ROOT/scripts/check-ai.mjs" \
  "$SSH_USER@$AI_HOST:$REMOTE_DIR/scripts/"

sshpass -e rsync -azP -e "$RSYNC_SSH" \
  "$REPO_ROOT/infra/qdrant/docker-compose.yml" \
  "$SSH_USER@$AI_HOST:$REMOTE_DIR/infra/qdrant/docker-compose.yml"

echo "2. Qdrant + uvicorn di $AI_HOST (pm2 name ai-service). Tidak sentuh midcsi."
sshpass -e ssh -T -o StrictHostKeyChecking=no "$SSH_USER@$AI_HOST" << EOF
  set -e
  chmod +x $REMOTE_DIR/scripts/start-qdrant.sh
  $REMOTE_DIR/scripts/start-qdrant.sh
  cd $REMOTE_DIR/backend-nexuscore
  if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
    . .venv/bin/activate
    pip install -U pip
    pip install -e .
  fi
  PY=$REMOTE_DIR/backend-nexuscore/.venv/bin/python
  if pm2 describe ai-service >/dev/null 2>&1; then
    pm2 delete ai-service || true
  fi
  pm2 start "\$PY" --name ai-service --cwd $REMOTE_DIR/backend-nexuscore --update-env -- \
    -m uvicorn app.main:app --host 0.0.0.0 --port 7080
  pm2 save
  cd $REMOTE_DIR/backend-nexuscore
  node $REMOTE_DIR/scripts/check-ai.mjs
EOF

echo "Selesai NexusCore di $AI_HOST. Hub MIDCSI tidak di-restart."
