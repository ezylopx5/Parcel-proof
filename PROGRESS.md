# Progress log

The coding agent's log: what's done, what's next, blockers, and decisions with reasons. Newest first.

## M0: scaffold and spikes (17 Dec 2026)

**Done**
- Repo created at 11:23 IST on 17 Dec, inside the build window. `AGENTS.md` is the brief; ADR-001 to ADR-011 are in `docs/adr/`.
- Backend package `parcelproof` (Python 3.12, uv): settings and pipeline config with SHA-256, ULIDs, server timestamps.
- `core/crypto.py`: chunk hash chain, ECDSA P-256 signing with raw r‖s signatures (the WebCrypto format), HMAC tokens, scrypt passwords, QR seal HMAC.
- `core/schema.sql`: 11 tables. Triggers lock the claim, the signed report and the decision; ledger rows are immutable; the audit log is append-only and hash-chained.
- Cedar: 12 policies in `policies/parcelproof.cedar`, all with `@id`, validated against `policies/schema.json`. `core/authz.py` maps Cedar's positional reasons (`policy0`…) back to the `@id`s for the audit log.
- `scripts/init_keys.py` (key and secrets in `~/.parcelproof`, public key in `keys/`), `scripts/seed.py` (3 users, 3 products, 6 orders, idempotent).
- Model host (`parcelproof.modelhost`) for Colab: `/health`, `/detect` (Grounding DINO Base), token-checked passthrough to Ollama for `chat/generate/show/tags/ps/version` only. Start script, notebook, and `scripts/check_model_host.py` for the end-to-end check.
- Tests: 47 passing (crypto, chain, signatures, tokens, seal, all 12 Cedar policies plus default-deny cases, DB triggers, audit chain tamper detection).

**Decisions**
- *Sync SQLite in FastAPI:* ADR-002 chose stdlib `sqlite3`, which is synchronous. Routes that touch the DB are plain `def`, which FastAPI runs in its threadpool; only the raw-body chunk upload is `async`. This is the supported FastAPI pattern for sync drivers.
- *Session events in their own table* (`session_events`) instead of a JSON column on `sessions`: events are append-only and arrive one at a time, so a table avoids read-modify-write races.
- *Verifier prompts stay on the Mac.* The model host exposes Ollama's chat API instead of `/verify/*` endpoints, so prompts and rules are versioned with the pipeline and the host stays generic. ADR-011 updated.
- *Model host port 8766*, because Colab helper tools often hold 8765.
- *No `imagehash` dependency:* the perceptual hash will be a short DCT implementation on OpenCV/numpy, avoiding scipy and PyWavelets on the Mac's tight disk.
- *Ledger rows can be deleted* (for the 30-day retention cleanup) but never updated. The audit log can be neither.
- *Demo password* `parcelproof-demo` for the three seeded accounts is in the repo on purpose: local demo data, documented in the README.

**Next (M1)**
- FastAPI app: auth, orders, sessions, chunk upload with server hash check, events, finalize with locked claim; Cedar on every route; audit rows.
- Next.js app: login, orders, order detail, guided capture (6 steps, hints, MediaRecorder 2 s chunks, upload queue), claim screen.
- LAN check on the Android phone (needs the user; see below).

**Needs the user**
- Create the GitHub repo and send its URL so the local commits can be pushed.
- Android phone on the same Wi-Fi for the M1 capture test.
