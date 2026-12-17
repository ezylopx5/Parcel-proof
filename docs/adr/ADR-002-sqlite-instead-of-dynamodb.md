# ADR-002: SQLite instead of DynamoDB

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** One machine, a handful of users, and the need for an append-only audit log and an immutable claim.
- **Decision:** SQLite through Python's standard `sqlite3`, WAL mode, one file at `data/parcelproof.db`. Triggers make `audit` append-only and lock `cases.claim_json` once written.
- **Alternatives:** Postgres (another server to run); DynamoDB Local (needs Java or Docker).
- **Consequences:** No extra dependency. Single writer; fine at demo volume.
