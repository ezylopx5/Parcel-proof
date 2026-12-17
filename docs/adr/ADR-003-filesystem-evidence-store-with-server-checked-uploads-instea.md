# ADR-003: Filesystem evidence store with server-checked uploads instead of S3

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** The cloud design relied on S3 rejecting bytes that don't match a signed checksum, plus Object Lock.
- **Decision:** The browser PUTs each chunk to the API with its SHA-256. The API hashes the bytes it receives, rejects a mismatch, stamps `received_at` and writes the file once (exclusive create, then read-only mode). Files live under `data/evidence/` (git-ignored). The signed manifest covers every file.
- **Alternatives:** MinIO (another server); LocalStack S3 (see ADR-001).
- **Consequences:** The checksum check is done by our own server rather than a third party. Write-once is a file permission, not a lock: tamper detection comes from the signed manifest, and the write-up says so plainly.
