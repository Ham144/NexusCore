#!/usr/bin/env bash
set -euo pipefail

export PATH="/home/ham/.nvm/versions/node/v20.19.4/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

"$ROOT/scripts/ensure-nexuscore-data.sh"
pm2 resurrect
