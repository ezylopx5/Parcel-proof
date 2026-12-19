PY := backend/.venv/bin/python

.PHONY: setup keys seed test lint api worker analyse verify tamper archive writeup-pdf golden labels e2e-verify e2e-review web web-prod dev lan types e2e inspect cleanup clean-data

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
	cd backend && .venv/bin/uvicorn parcelproof.api.main:app --host 127.0.0.1 --port 8000 --no-access-log

worker:           ## analysis worker (calls the Colab model host)
	cd backend && .venv/bin/python -m parcelproof.worker

analyse:          ## run the pipeline on one case and print the summary: make analyse [CASE=id] [STUB=1]
	cd backend && .venv/bin/python -m parcelproof.worker.run_local $(CASE) $(if $(STUB),--stub,)

verify:           ## check a signed case like the Verify page does: make verify CASE=id
	$(PY) scripts/verify_case.py $(CASE)

tamper:           ## integrity demo: flip one byte of a case's video (make tamper CASE=id), undo with RESTORE=1
	$(PY) scripts/tamper_test.py $(CASE) $(if $(RESTORE),--restore,)

archive:          ## lock a copy of every signed manifest in Amazon S3 (needs PP_S3_BUCKET): make archive
	$(PY) scripts/archive_reports.py

writeup-pdf:      ## print docs/writeup-short.html to docs/ParcelProof-writeup.pdf with headless Chrome (macOS)
	"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --disable-gpu --no-pdf-header-footer \
	  --print-to-pdf="$(CURDIR)/docs/ParcelProof-writeup.pdf" "file://$(CURDIR)/docs/writeup-short.html"

golden:           ## golden-set tables: make golden [BT=0.25,0.30,0.35,0.40]
	$(PY) scripts/golden_run.py $(if $(BT),--box-threshold $(BT),)

labels:           ## printable mock labels with QR seals for every order (data/labels/labels.pdf)
	$(PY) scripts/make_labels.py

web:              ## Next.js on 0.0.0.0:3000 (reachable from the phone)
	cd apps/web && npm run dev -- --hostname 0.0.0.0 --port 3000

web-prod:         ## production build of the web app on 0.0.0.0:3000
	cd apps/web && npx next build && npx next start --hostname 0.0.0.0 --port 3000

types:            ## regenerate apps/web/lib/api-types.gen.ts from the FastAPI schema
	scripts/gen_api_types.sh

e2e:              ## capture smoke test in Chrome with a fake camera (needs make api and make web running)
	@test -f data/fixtures/fakecam.y4m || ffmpeg -loglevel error -y -loop 1 -i data/fixtures/coco-39769.jpg -t 2 -r 15 \
	  -vf "scale=640:480:force_original_aspect_ratio=increase,crop=640:480" -pix_fmt yuv420p data/fixtures/fakecam.y4m
	cd apps/web && node e2e/capture-smoke.mjs --video $(CURDIR)/data/fixtures/fakecam.y4m  # Chrome needs an absolute path

e2e-verify:       ## Verify page in Chrome: verified, one flipped byte fails, restored (make e2e-verify CASE=id)
	cd apps/web && node e2e/verify-page.mjs $(CASE)

e2e-review:       ## customer and reviewer pages in Chrome, read-only (make e2e-review CASE=id [WHO=ravi])
	cd apps/web && node e2e/review-flow.mjs $(CASE) --customer $(or $(WHO),asha)

inspect:          ## what the newest case stored: ledger, re-hash, events, playable segments
	$(PY) scripts/inspect_case.py

dev:              ## api + worker + web together
	scripts/dev.sh

lan:              ## print the URL to open on the phone
	scripts/lan_url.sh

cleanup:          ## retention: list (or with APPLY=1 delete) cases past 30 days and unfinished sessions past a day
	backend/.venv/bin/python scripts/cleanup.py $(if $(APPLY),--apply,)

clean-data:       ## delete derived media only (evidence and DB are kept)
	rm -rf data/derived
