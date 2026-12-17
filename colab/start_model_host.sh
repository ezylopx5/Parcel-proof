#!/usr/bin/env bash
# Starts the ParcelProof model host on a Colab GPU runtime and opens a Cloudflare quick tunnel.
# Usage (from the repo root on Colab):  MODEL_HOST_TOKEN=... bash colab/start_model_host.sh
# Prints MODEL_HOST_URL and MODEL_HOST_TOKEN for the Mac's .env when ready.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK=/content/pp-host
PORT="${MODEL_HOST_PORT:-8766}"
VLM_MODEL_ID="${VLM_MODEL_ID:-qwen3-vl:8b-instruct}"
DETECTOR_MODEL_ID="${DETECTOR_MODEL_ID:-IDEA-Research/grounding-dino-base}"
mkdir -p "$WORK"
cd "$WORK"

if [[ -z "${MODEL_HOST_TOKEN:-}" ]]; then
  MODEL_HOST_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
  echo "No MODEL_HOST_TOKEN given; generated a new one for this session."
fi
export MODEL_HOST_TOKEN VLM_MODEL_ID DETECTOR_MODEL_ID

echo "== 1/5 Python packages"
pip install -q "fastapi>=0.115" "uvicorn>=0.30" "httpx>=0.27" "python-multipart>=0.0.9" "transformers>=4.51" > pip.log 2>&1

echo "== 2/5 Ollama"
if ! command -v ollama > /dev/null; then
  (apt-get -qq install -y zstd > /dev/null 2>&1 || true)
  curl -fsSL https://ollama.com/install.sh | sh > ollama-install.log 2>&1
fi
if ! curl -s -m 2 http://127.0.0.1:11434/api/version > /dev/null; then
  OLLAMA_HOST=127.0.0.1:11434 OLLAMA_KEEP_ALIVE=60m nohup ollama serve > ollama.log 2>&1 &
  for _ in $(seq 1 30); do curl -s -m 2 http://127.0.0.1:11434/api/version > /dev/null && break; sleep 1; done
fi
ollama pull "$VLM_MODEL_ID" > pull.log 2>&1

echo "== 3/5 Model host on 127.0.0.1:$PORT"
pkill -f "uvicorn parcelproof.modelhost.app" 2>/dev/null || true
PYTHONPATH="$REPO_ROOT/backend" nohup python3 -m uvicorn parcelproof.modelhost.app:app \
  --host 127.0.0.1 --port "$PORT" --log-level warning > host.log 2>&1 &

echo "== 4/5 Cloudflare quick tunnel"
if [[ ! -x "$WORK/cloudflared" ]]; then
  curl -fsSL -o "$WORK/cloudflared" https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
  chmod +x "$WORK/cloudflared"
fi
pkill -f "cloudflared tunnel --url http://127.0.0.1:$PORT" 2>/dev/null || true
nohup "$WORK/cloudflared" tunnel --no-autoupdate --url "http://127.0.0.1:$PORT" > tunnel.log 2>&1 &
URL=""
for _ in $(seq 1 60); do
  URL="$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' tunnel.log | head -1 || true)"
  [[ -n "$URL" ]] && break
  sleep 1
done
[[ -n "$URL" ]] || { echo "tunnel did not start; see $WORK/tunnel.log"; exit 1; }

echo "== 5/5 Waiting for the models to load and warm up (first start can take 3-4 minutes)"
for _ in $(seq 1 120); do
  H="$(curl -s -m 5 -H "Authorization: Bearer $MODEL_HOST_TOKEN" "http://127.0.0.1:$PORT/health" || true)"
  if echo "$H" | grep -q '"warm":true'; then break; fi
  if echo "$H" | grep -q '"warm_error":"'; then echo "warm-up error: $H"; break; fi
  sleep 5
done
echo "$H"
printf '%s\n' "$URL" > "$WORK/url"
echo
echo "=== Paste these two lines into parcelproof/.env on the Mac (or run scripts/set_model_host.sh) ==="
echo "MODEL_HOST_URL=$URL"
echo "MODEL_HOST_TOKEN=$MODEL_HOST_TOKEN"
