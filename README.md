# ParcelProof

**A neutral witness for the unboxing.** ParcelProof guides a customer through recording a parcel unboxing on their phone, compares what the order should contain with what the footage shows, and produces a signed evidence report that both the customer and the seller can check. It backs an honest missing-item claim, and it flags claims the footage contradicts, without ever calling anyone a fraud.

Built for WeMakeDevs Winter Hacks (17–20 Dec 2026). The project brief and every design decision are in [AGENTS.md](AGENTS.md) and [docs/adr](docs/adr/README.md).

> Status: feature-complete for the hackathon (milestones M0–M6, see [PROGRESS.md](PROGRESS.md)). Write-up:
> [docs/writeup.md](docs/writeup.md). Security checklist: [docs/security.md](docs/security.md).

## How it works

1. The customer records six guided steps in one take: label, sealed box, opening, unpacking, a flat-lay of every item, and the empty box.
2. Video streams to the server in 2-second chunks. The server checks each chunk's SHA-256, stamps its arrival time, and writes it once.
3. The customer states their claim **before** seeing any result. The claim is locked.
4. A worker detects the expected items (Grounding DINO), has a second model confirm each one (qwen3-vl), and applies deterministic rules. An item is "observed" only when both models agree; anything uncertain is "inconclusive". A main-product
   check compares the main item with the listing (title and model number, read by the model and by OCR).
5. The report is signed (ECDSA P-256). Anyone can check it on the public Verify page; changing one byte of the evidence makes verification fail.
6. A **Strands Agents** assistant explains the result and drafts the seller notice. It can read the evidence but never change a status. **Cedar** policies decide every access, including what the agent may do.
7. A human reviewer on the seller's side makes the decision.

## Where AWS fits

- **[Strands Agents](https://strandsagents.com)** (AWS open source): the evidence assistant. Read-only tools, typed output, and a code guard that discards any output that disagrees with the pipeline's statuses.
- **[Cedar](https://www.cedarpolicy.com)** (AWS open source): every API route and every agent tool call is authorized by the policies in [policies/parcelproof.cedar](policies/parcelproof.cedar). The agent is forbidden from deciding claims or setting statuses.

No AWS account or paid service is used: the app runs on a laptop and the two models run on a Colab GPU.

## Quick start (macOS)

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22+ (tested on 25), FFmpeg, Tesseract, Google Chrome (for `make e2e`), an Android phone with Chrome, and a Google account for Colab.

```bash
make setup      # Python venv + web app dependencies
make keys       # signing key and secrets in ~/.parcelproof; public key in keys/
make seed       # demo users, catalog and orders
make test       # all tests run without a GPU
```

Model host: open [colab/model_host.ipynb](colab/model_host.ipynb) in Colab with a GPU runtime, run all cells, then on the Mac:

```bash
scripts/set_model_host.sh <MODEL_HOST_URL> <MODEL_HOST_TOKEN>
```

Run the app (API on localhost:8000, web app on port 3000 for the phone):

```bash
make dev          # or PROD=1 make dev for a production build (better on the phone)
make lan          # prints the URL to open on the phone and the one-time Chrome setup
```

On the Android phone, Chrome only allows the camera on a secure origin. Open
`chrome://flags/#unsafely-treat-insecure-origin-as-secure`, add the URL `make lan` printed
(for example `http://192.168.1.11:3000`), enable it and relaunch Chrome. Without shared Wi-Fi, connect
by USB and run `adb reverse tcp:3000 tcp:3000`, then open `http://localhost:3000` on the phone.

Check a recording: `make inspect` shows what the newest case stored (ledger, re-hashed files, step
events, and whether each video segment decodes). `make e2e` runs the whole capture flow in Chrome with
a fake camera.

Labels: `make labels` writes printable mock shipping labels (order ID plus a signed QR seal) to
`data/labels/`; reviewers can also download one per order from `/review/orders`. Tape one to each parcel; the worker reads the seal or the order ID to bind the recording
to its order.

Check a report: every signed case has a public page at `/verify/<case_id>` that checks the signature in
the browser and has the server re-hash every file. `make verify CASE=<id>` does the same from the
terminal. `make tamper CASE=<id>` flips one byte of the case's video so you can watch verification fail;
`make tamper CASE=<id> RESTORE=1` flips it back.

Analyse without signing: `make analyse CASE=<id>` runs the pipeline and prints the statuses; `make golden`
replays the labelled golden set (`tests/golden/labels.csv`), optionally over several detector thresholds
(`make golden BT=0.25,0.30,0.35,0.40`).

Review: sign in as the reviewer to see the queue at `/review`. Each case page has the playback video with
step and evidence markers, annotated stills, the item table, an integrity panel with reviewer-only signals,
the assistant's brief, a decision form (a person decides, with a reason) and the **Access and agent trace**
panel: every Cedar decision and every tool call the Strands agent made, including the actions Cedar denied
it. `scripts/explain_case.py <id>` reruns the assistant on a signed case and prints the trace;
`make e2e-review CASE=<id>` walks the customer and reviewer pages in Chrome (read-only; the script
also takes `--send` and `--decide`).

Verify links in seller notices use `PP_PUBLIC_URL`; `make dev` sets it to the Mac's LAN address so they open
on the phone.

Test videos recorded outside the app (for example with a phone's camera app) can be imported as cases,
in a separate data folder so the demo accounts stay as they are:

```bash
export PP_DATA_DIR=$PWD/data/imports
backend/.venv/bin/python scripts/seed.py --imports      # adds the real test products, orders ORD-1007..1009
backend/.venv/bin/python scripts/import_video.py IMG_4789.MOV --order ORD-1007 \
    --steps label=0,sealed=4,open=22,unpack=26,empty_box=47,flatlay=50
backend/.venv/bin/python scripts/golden_run.py --labels data/imports/labels.csv
```

An import is never passed off as a live capture: every server time is the import time, so the report shows
"faster than live", and the audit log records the source file's name and SHA-256.

Retention: `make cleanup` lists cases older than 30 days and capture sessions left open for more than a day;
`make cleanup APPLY=1` deletes them (files and rows) and records each deletion in the audit log.

Demo logins (local demo only, password `parcelproof-demo`): `asha@demo.parcelproof` and `ravi@demo.parcelproof` (customers), `meera@demo.parcelproof` (seller reviewer).

## Versions

Backend: Python 3.12, FastAPI 0.168, Pydantic 2.14, cedarpy 4.12.2, cryptography 51, strands-agents 1.70.
Web: Next.js 16.5.3 (App Router, Cache Components), React 19.3, Tailwind CSS 4.3, TypeScript 5.

## Signing key

Reports are signed with the key whose public half is in [keys/signing-public.pem](keys/signing-public.pem).

Fingerprint: `f1e8:d57e:7c12:9944:b92c:dc96:05a3:9f39`

## Built with

Claude Code (AI coding assistant) was used to write this project. Demo video script: [docs/demo-script.md](docs/demo-script.md).

## License

MIT
