#!/usr/bin/env bash
# Regenerate apps/web/lib/api-types.gen.ts from the FastAPI OpenAPI schema (Pydantic models are the source).
set -euo pipefail
cd "$(dirname "$0")/.."
backend/.venv/bin/python - > apps/web/lib/openapi.json <<'PY'
import json, sys
sys.path.insert(0, "backend")
from parcelproof.api.main import create_app
print(json.dumps(create_app().openapi(), indent=1, sort_keys=True))
PY
cd apps/web && npx openapi-typescript lib/openapi.json -o lib/api-types.gen.ts
