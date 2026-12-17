#!/usr/bin/env bash
# Start the API (localhost:8000), the worker (once it exists) and the web app (0.0.0.0:3000) together.
# Ctrl-C stops all of them. PROD=1 serves a production build (next build + next start) instead of next dev.
set -euo pipefail
cd "$(dirname "$0")/.."
pids=()
cleanup() { trap - INT TERM EXIT; kill "${pids[@]}" 2>/dev/null || true; wait 2>/dev/null || true; }
trap cleanup INT TERM EXIT

(cd backend && exec .venv/bin/uvicorn parcelproof.api.main:app --host 127.0.0.1 --port 8000) &
pids+=($!)

if [ -f backend/parcelproof/worker/__main__.py ]; then
  (cd backend && exec .venv/bin/python -m parcelproof.worker) &
  pids+=($!)
fi

if [ "${PROD:-0}" = "1" ]; then
  (cd apps/web && npx next build && exec npx next start --hostname 0.0.0.0 --port 3000) &
else
  (cd apps/web && exec npx next dev --hostname 0.0.0.0 --port 3000) &
fi
pids+=($!)

sleep 3
scripts/lan_url.sh || true
wait
