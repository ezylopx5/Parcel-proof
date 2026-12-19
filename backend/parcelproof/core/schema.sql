-- ParcelProof SQLite schema. Applied on every start (idempotent).
-- Every timestamp the evidence relies on is set by the server.

CREATE TABLE IF NOT EXISTS users (
  user_id        TEXT PRIMARY KEY,
  email          TEXT NOT NULL UNIQUE,
  display_name   TEXT NOT NULL,
  role           TEXT NOT NULL CHECK (role IN ('customer', 'reviewer')),
  seller_id      TEXT,
  password_hash  TEXT NOT NULL,
  created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
  product_id       TEXT PRIMARY KEY,
  seller_id        TEXT NOT NULL,
  title            TEXT NOT NULL,
  model_number     TEXT,
  reference_image  TEXT,
  items_json       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
  order_id     TEXT PRIMARY KEY,
  customer_id  TEXT NOT NULL REFERENCES users(user_id),
  seller_id    TEXT NOT NULL,
  product_id   TEXT NOT NULL REFERENCES products(product_id),
  seal_nonce   TEXT NOT NULL,
  status       TEXT NOT NULL,
  created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_seller ON orders(seller_id);

CREATE TABLE IF NOT EXISTS sessions (
  session_id    TEXT PRIMARY KEY,
  order_id      TEXT NOT NULL REFERENCES orders(order_id),
  owner_id      TEXT NOT NULL REFERENCES users(user_id),
  case_id       TEXT,
  mode          TEXT NOT NULL CHECK (mode IN ('unboxing', 'packing', 'followup')),
  nonce         TEXT NOT NULL,
  started_at    TEXT NOT NULL,
  finalized_at  TEXT,
  status        TEXT NOT NULL CHECK (status IN ('open', 'finalized', 'analyzing', 'done', 'failed')),
  mime_type     TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_order ON sessions(order_id);

-- Step markers, skips, segment starts and interruptions. Append-only.
CREATE TABLE IF NOT EXISTS session_events (
  event_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id   TEXT NOT NULL REFERENCES sessions(session_id),
  type         TEXT NOT NULL CHECK (type IN ('step', 'skip', 'segment_start', 'interrupted', 'stop')),
  step         TEXT,
  offset_ms    INTEGER,
  segment      INTEGER NOT NULL DEFAULT 0,
  received_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_session ON session_events(session_id, event_id);
CREATE TRIGGER IF NOT EXISTS session_events_no_update BEFORE UPDATE ON session_events
BEGIN SELECT RAISE(ABORT, 'session events are append-only'); END;

-- The chunk ledger: one row per uploaded chunk, hash checked by the server on arrival.
CREATE TABLE IF NOT EXISTS ledger (
  session_id   TEXT NOT NULL REFERENCES sessions(session_id),
  seq          INTEGER NOT NULL CHECK (seq >= 0),
  segment      INTEGER NOT NULL CHECK (segment >= 0),
  kind         TEXT NOT NULL CHECK (kind IN ('video', 'still')),
  path         TEXT NOT NULL,
  sha256_b64   TEXT NOT NULL,
  size         INTEGER NOT NULL CHECK (size > 0),
  received_at  TEXT NOT NULL,
  step         TEXT,  -- stills only: the guided step it was taken in (added last, see db._ADDED_COLUMNS)
  PRIMARY KEY (session_id, seq)
);
CREATE TRIGGER IF NOT EXISTS ledger_no_update BEFORE UPDATE ON ledger
BEGIN SELECT RAISE(ABORT, 'ledger rows are immutable'); END;

CREATE TABLE IF NOT EXISTS cases (
  case_id            TEXT PRIMARY KEY,
  order_id           TEXT NOT NULL REFERENCES orders(order_id),
  customer_id        TEXT NOT NULL,
  seller_id          TEXT NOT NULL,
  session_ids_json   TEXT NOT NULL,
  claim_json         TEXT NOT NULL,
  claim_stated_at    TEXT NOT NULL,
  status             TEXT NOT NULL CHECK (status IN ('queued', 'analyzing', 'ready', 'failed')),
  report_path        TEXT,
  manifest_path      TEXT,
  signature_b64      TEXT,
  evidence_strength  TEXT,
  outcomes_json      TEXT,
  agent_output_json  TEXT,
  notice_draft       TEXT,
  notice_sent_at     TEXT,
  decision_json      TEXT,
  created_at         TEXT NOT NULL,
  updated_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cases_seller ON cases(seller_id, created_at);
CREATE INDEX IF NOT EXISTS idx_cases_customer ON cases(customer_id, created_at);

-- The claim is locked once stated: no later edit can change what the customer said or when.
CREATE TRIGGER IF NOT EXISTS cases_claim_locked BEFORE UPDATE ON cases
WHEN NEW.claim_json IS NOT OLD.claim_json
  OR NEW.claim_stated_at IS NOT OLD.claim_stated_at
  OR NEW.customer_id IS NOT OLD.customer_id
  OR NEW.order_id IS NOT OLD.order_id
BEGIN SELECT RAISE(ABORT, 'claim is locked'); END;

-- Once a report is signed, its paths and signature can't change.
CREATE TRIGGER IF NOT EXISTS cases_signature_locked BEFORE UPDATE ON cases
WHEN OLD.signature_b64 IS NOT NULL AND (
     NEW.signature_b64 IS NOT OLD.signature_b64
  OR NEW.report_path IS NOT OLD.report_path
  OR NEW.manifest_path IS NOT OLD.manifest_path)
BEGIN SELECT RAISE(ABORT, 'signed report is locked'); END;

-- A decision, once made, stays.
CREATE TRIGGER IF NOT EXISTS cases_decision_locked BEFORE UPDATE ON cases
WHEN OLD.decision_json IS NOT NULL AND NEW.decision_json IS NOT OLD.decision_json
BEGIN SELECT RAISE(ABORT, 'decision is locked'); END;

CREATE TABLE IF NOT EXISTS jobs (
  job_id      TEXT PRIMARY KEY,
  case_id     TEXT NOT NULL REFERENCES cases(case_id),
  status      TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed')),
  attempts    INTEGER NOT NULL DEFAULT 0,
  locked_at   TEXT,
  not_before  TEXT,
  last_error  TEXT,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, created_at);

CREATE TABLE IF NOT EXISTS notifications (
  notification_id  TEXT PRIMARY KEY,
  user_id          TEXT NOT NULL REFERENCES users(user_id),
  case_id          TEXT,
  kind             TEXT NOT NULL,
  body             TEXT NOT NULL,
  created_at       TEXT NOT NULL,
  read_at          TEXT
);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, created_at);

CREATE TABLE IF NOT EXISTS agent_runs (
  run_id           TEXT PRIMARY KEY,
  case_id          TEXT NOT NULL,
  kind             TEXT NOT NULL,
  model_id         TEXT,
  prompt_sha256    TEXT,
  tool_calls_json  TEXT NOT NULL DEFAULT '[]',
  output_json      TEXT,
  accepted         INTEGER NOT NULL DEFAULT 0,
  fallback_reason  TEXT,
  duration_ms      INTEGER,
  created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_runs_case ON agent_runs(case_id, created_at);

-- Hash-chained, append-only audit log. Each row's hash covers the previous row's hash.
CREATE TABLE IF NOT EXISTS audit (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id       TEXT,
  ts            TEXT NOT NULL,
  actor         TEXT NOT NULL,
  event         TEXT NOT NULL,
  details_json  TEXT NOT NULL,
  prev_hash     TEXT NOT NULL,
  hash          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_case ON audit(case_id, id);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

-- Where each signed manifest's locked copy lives in Amazon S3 (Object Lock, compliance mode). Write-once.
CREATE TABLE IF NOT EXISTS cloud_archive (
  case_id              TEXT PRIMARY KEY,
  bucket               TEXT NOT NULL,
  region               TEXT NOT NULL,
  manifest_key         TEXT NOT NULL,
  manifest_version_id  TEXT,
  signature_key        TEXT NOT NULL,
  signature_version_id TEXT,
  manifest_sha256_b64  TEXT NOT NULL,
  lock_mode            TEXT NOT NULL,
  retain_until         TEXT NOT NULL,
  archived_at          TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS cloud_archive_no_update BEFORE UPDATE ON cloud_archive
BEGIN SELECT RAISE(ABORT, 'cloud archive record is write-once'); END;
CREATE TRIGGER IF NOT EXISTS cloud_archive_no_delete BEFORE DELETE ON cloud_archive
BEGIN SELECT RAISE(ABORT, 'cloud archive record is write-once'); END;
