#!/usr/bin/env bash
# Update MODEL_HOST_URL and MODEL_HOST_TOKEN in .env, then check the host answers.
# Usage: scripts/set_model_host.sh https://xxxx.trycloudflare.com <token>
set -euo pipefail
cd "$(dirname "$0")/.."
URL="${1:?usage: set_model_host.sh <url> <token>}"
TOKEN="${2:?usage: set_model_host.sh <url> <token>}"
touch .env
chmod 600 .env
grep -v -E '^(MODEL_HOST_URL|MODEL_HOST_TOKEN)=' .env > .env.tmp || true
printf 'MODEL_HOST_URL=%s\nMODEL_HOST_TOKEN=%s\n' "${URL%/}" "$TOKEN" >> .env.tmp
mv .env.tmp .env
chmod 600 .env
echo "Updated .env. Checking the model host..."
curl -s -m 15 -H "Authorization: Bearer $TOKEN" "${URL%/}/health" && echo
