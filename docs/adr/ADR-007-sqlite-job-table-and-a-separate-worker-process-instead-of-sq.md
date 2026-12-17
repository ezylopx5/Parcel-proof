# ADR-007: SQLite job table and a separate worker process instead of SQS and EC2

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** Analysis takes minutes and loads models; the API must stay responsive.
- **Decision:** `finalize` inserts a row into `jobs`. A separate process (`python -m parcelproof.worker`) claims jobs with a lease, at most 3 attempts, then marks them `failed` (the dead-letter equivalent).
- **Alternatives:** Celery or RQ (need Redis); FastAPI background tasks (would hold model memory inside the API process).
- **Consequences:** One job runs at a time, so the model host sees one case's requests at once. Jobs that fail because the host is down are retried later instead of failing the case.
