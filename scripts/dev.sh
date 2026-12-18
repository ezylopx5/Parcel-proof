#!/usr/bin/env bash
# Start the API (localhost:8000), the analysis worker and the web app (0.0.0.0:3000) together.
# Ctrl-C stops all of them. PROD=1 serves a production build (next build + next start) instead of next dev.
set -euo pipefail
cd "$(dirname "$0")/.."
pids=()
cleanup() { trap - INT TERM EXIT; kill "${pids[@]}" 2>/dev/null || true; wait 2>/dev/null || true; }
trap cleanup INT TERM EXIT

# Links the app writes (the verify link in a seller notice) should open on the phone, so use the LAN address.
if [ -z "${PP_PUBLIC_URL:-}" ]; then
  for ifc in en0 en1 en2 bridge100; do
    ip=$(ipconfig getifaddr "$ifc" 2>/dev/null || true)
    [ -n "$ip" ] && break
  done
  [ -n "${ip:-}" ] && export PP_PUBLIC_URL="http://$ip:3000"
fi

(cd backend && exec .venv/bin/uvicorn parcelproof.api.main:app --host 127.0.0.1 --port 8000 --no-access-log) &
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
