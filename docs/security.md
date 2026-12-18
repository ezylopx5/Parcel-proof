# Security checklist

What ParcelProof protects, how, and what it does not. Checked on 18 Dec 2026 (M6).

ParcelProof is a local demo: one laptop on a trusted network, plain HTTP on the LAN, and models on a
Colab GPU. The controls below are real. The deployment is not a production one (see "Not covered").

## Access

- [x] **Every data route needs a bearer token and a Cedar decision.** The 16 routes for orders,
  sessions, chunks, cases, review, notifications and seals each call Cedar before reading or writing.
  The 13 policies in [policies/parcelproof.cedar](../policies/parcelproof.cedar) deny by default.
- [x] **Routes without Cedar, on purpose:**
  - `POST /api/auth/login`: throttled (see below).
  - `GET /api/health`: no data.
  - `GET /api/me`: needs a token, and only returns the caller's own profile.
  - `GET /api/verify/{case_id}`: public by design. It returns only signed bytes and re-hashes.
  - `GET /api/media/{token}`: the token is the permission (see "Media").
- [x] **Ownership is checked in policy.**
  - A customer can only reach their own orders, sessions, cases and notifications.
  - A reviewer can only reach cases and orders of their own seller.
- [x] **Customers never see the reviewer's material.** The reviewer-only risk signals, the reviewer
  brief, the step marks and the claim count are all cut by the Cedar action `ViewRiskSignals`.
- [x] **The agent has its own principal** (`Agent::"evidence-assistant"`).
  - It may read the case and draft text (`agent-read-and-draft`).
  - It is forbidden to decide, send or set statuses (`agent-never-decides`,
    `statuses-come-from-code`).
  - Every tool call is checked and logged, and the denials are shown in the trace panel.
- [x] **Login.**
  - Passwords are stored with scrypt.
  - After 5 failed logins for one email within 5 minutes, logins for that email get HTTP 429.
  - An unknown email costs the same scrypt check, so timing does not reveal which accounts exist.
  - Tokens are HMAC-signed and last 12 hours.
- [x] **CORS** allows only `PP_CORS_ORIGINS` (default `http://localhost:3000`).

## Evidence

- [x] **Uploads are checked by the server.**
  - Chunks are at most 8 MiB.
  - Only open sessions owned by the caller accept chunks.
  - The session ID is in every path, and the server chooses every file name.
  - The server re-checks each chunk's SHA-256, writes the chunk once and stamps its arrival time.
- [x] **The database refuses tampering.** Triggers lock the claim, the signed report and the
  decision. Ledger rows can never be updated. The audit log is append-only and hash-chained.
- [x] **Reports are signed** with ECDSA P-256.
  - The public Verify page checks the signature in the browser against the key committed in
    [keys/](../keys/), not against a key the server sends.
  - The server re-hashes every listed file. Changing one byte makes verification fail and names the
    file.
- [x] **Media links are capability URLs.**
  - They are minted only after Cedar allows `ViewCase`.
  - Each link is good for one file for 5 minutes.
  - The access log is off (`uvicorn --no-access-log`), so these links never reach a log file.

## Secrets

- [x] The signing key, token secret and seal secret are in `~/.parcelproof/` with mode 600, outside
  the repo. Only `keys/signing-public.pem` is committed.
- [x] The model-host URL and token are in `.env`, which is git-ignored and written by
  `scripts/set_model_host.sh`. They are never put in the web app: its only environment variable is
  `PP_API_ORIGIN`.
- [x] Before each commit in this build, the staged diff was scanned for tunnel hosts, tokens and private keys.

## Model host (Colab)

- [x] Every route needs the bearer token.
- [x] Only `/detect`, `/health` and a passthrough to Ollama's `chat`, `generate`, `show`, `tags`, `ps`
  and `version` are exposed. There is no shell, no file access and nothing kept between requests.
- [x] Stop the Colab runtime when it is not in use. The tunnel URL and token change on every start.

## Web app

- [x] Headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Permissions-Policy: camera=(self), microphone=(), geolocation=()`.

## Data retention

- [x] `make cleanup` lists, and `make cleanup APPLY=1` deletes:
  - cases older than 30 days, with their sessions, chunks, evidence and derived files;
  - capture sessions left open for more than 24 hours.

  Each deletion leaves an audit row. The audit log itself is never deleted.

## Dependencies

- [x] `pip-audit` (348 packages from the locked backend environment): no known vulnerabilities.
- [x] `npm audit` (web app): 0 vulnerabilities.

## Not covered

- **The network.** The app runs over plain HTTP on a LAN (Chrome is told to treat that origin as
  secure for the camera). Use it on a trusted network only. A real deployment needs TLS.
- **Who holds the key.** "Locally verified" means the files match what this laptop signed. It does
  not prove the laptop was honest. The cloud path would use KMS signing and S3 Object Lock, so that
  no single operator holds the key or can rewrite the evidence.
- **The capture device.** A virtual camera or a staged unboxing can fool any recorder. ParcelProof
  checks pacing and continuity and reports what it saw. It does not claim to catch staging.
- **Throttling limits.** The login throttle is in memory and per process: it resets on restart and
  does not limit by IP address.
