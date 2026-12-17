PY := backend/.venv/bin/python

.PHONY: setup keys seed test lint api worker web dev lan clean-data

setup:            ## create the Python venv and install the web app
	cd backend && uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev]"
	cd apps/web && npm install

keys:             ## create the signing key and secrets in ~/.parcelproof, publish the public key
	$(PY) scripts/init_keys.py

seed:             ## demo users, catalog and orders (safe to re-run)
	$(PY) scripts/seed.py

test:             ## all Python tests (stub providers, no GPU needed)
	cd backend && .venv/bin/python -m pytest -q

lint:
	cd backend && .venv/bin/ruff check parcelproof ../tests ../scripts

api:              ## FastAPI on localhost:8000
	cd backend && .venv/bin/uvicorn parcelproof.api.main:app --host 127.0.0.1 --port 8000

worker:           ## analysis worker (calls the Colab model host)
	cd backend && .venv/bin/python -m parcelproof.worker

web:              ## Next.js on 0.0.0.0:3000 (reachable from the phone)
	cd apps/web && npm run dev -- --hostname 0.0.0.0 --port 3000

dev:              ## api + worker + web together
	scripts/dev.sh

lan:              ## print the URL to open on the phone
	scripts/lan_url.sh

clean-data:       ## delete derived media only (evidence and DB are kept)
	rm -rf data/derived
