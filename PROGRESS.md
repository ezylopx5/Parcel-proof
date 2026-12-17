# Progress log

The coding agent's log: what's done, what's next, blockers, and decisions with reasons. Newest first.

## M1: capture flow (17 Dec 2026)

**Done**
- API: login and `/me`; orders list and detail; `POST /api/sessions` (server nonce and `started_at`, capture thresholds from `config/pipeline.yaml`); chunk upload; step events; finalize; `GET /api/cases/{id}`. Cedar on every route; denials and state changes go to the audit log.
- Chunk upload: Cedar check *before* the body is read, 8 MB cap, server SHA-256 against `X-Chunk-Sha256` (422 on mismatch), write-once file, ledger row only while the session is still open (a late chunk after finalize is removed and refused), idempotent retries, 409 for the same seq with different bytes. A file left behind by a crash between write and insert is adopted on retry if its bytes match.
- Finalize: the claim is checked against the order's items, then case, job and a `claim_locked` audit entry are written in one transaction.
- Web app (`apps/web`, Next.js 16): sign-in with demo accounts, my orders, order detail, capture notice, six guided steps, claim screen, case page with polling. Types generated from the OpenAPI schema (`make types`).
- Capture (`lib/capture/`): `controller.ts` (state machine), `recorder.ts` (MP4 first, WebM fallback, one recorder per segment), `uploader.ts` (one request in flight, WebCrypto SHA-256 of the exact bytes sent, backoff retries), `hints.ts` (brightness, Laplacian sharpness, motion on a 160×120 canvas; `BarcodeDetector` for the QR hint), `steps.ts`. Stills are taken automatically once the picture is steady (1 at the label, 3 at the flat-lay) and tagged with their step. Backgrounding the tab or losing the camera ends the segment and posts `interrupted`; Continue starts a new segment. Wake lock while recording; soft warning at 2:30, hard stop at 5:00.
- Tools: `scripts/dev.sh`, `scripts/lan_url.sh`, `scripts/inspect_case.py` (`make inspect`), `e2e/capture-smoke.mjs` (`make e2e`).
- Tests: 58 pytest (10 new API tests, including checksum mismatch, seq conflict, write-once, claim lock, the late-chunk race and the ledger migration). Browser smoke test passes in Chrome 159 with a fake camera: six steps with one interruption and one skip, claim, case page.

**M1 check (browser, fake camera):** case `01MA1B07GVC0A78JH4J1BJKZ0C`: 16 chunks (13 video, 3 stills) with seq 0..15 and no gaps; every file re-hashes to its ledger value; two segments, each joining into valid H.264 (6.94 s and 16.93 s, matching the client offsets to within 70 ms); full event timeline including the interruption and the skip; locked claim and a queued job.

**M1 check (Android phone, Chrome, 17 Dec 12:52 IST): passed.** Case `01MA1E3SCBMR83DR7AM6QWAQM2`: a 2:30 guided recording, 70 chunks (66 video, 4 stills) with seq 0..69 and no gaps, 32.9 MB; every file re-hashes to its ledger value; the segment joins into valid H.264 720×1280 (149.97 s vs the client's stop offset of 150.04 s); stills tagged label 1, flat-lay 3; all six step events. A video chunk arrived about every 2.3 s, so the keyframe option works on the phone's encoder too. The campus Wi-Fi blocked phone-to-Mac traffic (client isolation); the phone's hotspot worked, as ADR-008 planned.

**Decisions**
- *Keyframe every 2 s* (`videoKeyFrameIntervalDuration`). Chrome's MP4 muxer only closes a fragment at a keyframe, so with the default GOP each "2 s" chunk was about 6 s long (3 chunks for 7 s). With the option: one chunk about every 1.9 s, which keeps the "chunks reach the server before the next ones are recorded" property and the 6 s gap threshold meaningful.
- *Stills by canvas grab, not `ImageCapture.takePhoto()`.* On Android, `takePhoto()` can reconfigure the camera and stall the running recording; a full-resolution canvas grab never interrupts it.
- *Ledger `step` column* for stills (new `X-Chunk-Step` header), so the worker knows which step a still belongs to. Added last in the table with a small additive migration in `init_db`, so new and migrated databases have the same column order.
- *Capture thresholds come from the server* (`StartSessionResponse.capture`), so `config/pipeline.yaml` stays the single place to tune them.
- *Client-side data fetching* with the bearer token in `localStorage`: the HMAC bearer tokens from section 5 live in the browser, and every page is behind the same auth. The capture page is all browser APIs anyway. Dynamic pages are a server `page.tsx` (metadata) wrapping a client component in `<Suspense>`, as Cache Components requires for `useParams`.
- *One origin for the phone:* Next.js rewrites `/api/*` to FastAPI, which listens on localhost only (checked: port 8000 refuses LAN connections; port 3000 serves the app and the proxy).
- *No shadcn/ui yet:* a handful of Tailwind components covers M1; shadcn would add Radix dependencies for no visible gain so far.

**Next (M2)**
- Worker loop with leased jobs; seal (re-hash, gaps, chain, pace check); assemble originals and `playback.mp4`; frames at 2 fps with quality scores and DCT phash; coverage; model-host detection client; annotated stills.

**Found in the phone test, to fix with the report page (M3/M4)**
- The case page lists claim items by ID ("charger") instead of name ("wall charger").
- "Checking every item…" shows while the case is only queued; it should say it is waiting until the worker starts.

**Needs the user**
- Create the GitHub repo and send its URL so the local commits can be pushed.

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
