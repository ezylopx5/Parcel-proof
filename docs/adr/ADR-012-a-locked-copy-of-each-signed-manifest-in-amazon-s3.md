# ADR-012: A locked copy of each signed manifest in Amazon S3

**Status:** Accepted, 19 Dec 2026. Amends ADR-001 and ADR-003 for one small piece.

- **Context:** The Winter Hacks team received $25 of AWS credits. ADR-004 left a gap: whoever controls the Mac
  could change a report and re-sign it with the same key, and the Verify page would still pass.
- **Decision:** After signing, the worker uploads `manifest.json` and `manifest.sig` to an S3 bucket in
  ap-south-1 created with Object Lock, each version in **compliance mode** for 30 days, with a SHA-256 checksum
  that S3 checks and stores. The database keeps the key and version ID in a write-once `cloud_archive` table. The
  Verify page compares the local manifest with the checksum S3 holds for that version. The upload uses an IAM
  user whose policy allows only put, get and list on that bucket; it cannot delete anything. Its key is a profile
  in `~/.aws/credentials`, never in the repo. Without `PP_S3_BUCKET` nothing is uploaded, and an upload failure is
  logged and audited without blocking the case.
- **What leaves the Mac:** only the manifest (file hashes, sizes and arrival times, order and session IDs, model
  and pipeline versions) and its signature. No video, photos, names or report text.
- **Alternatives:** Moving the evidence store to S3 (the whole video leaves the Mac and the build changes late);
  KMS signing (changes the key the Verify page trusts); a public transparency log (more moving parts).
- **Consequences:** A report re-signed after it was archived shows "Doesn't match the copy locked in Amazon S3".
  Re-signing before the upload is not caught, and someone with the AWS account could still upload a second,
  different version: the record keeps the first version ID, which compliance mode keeps for 30 days. Costs
  cents. Locked test objects stay until their retention ends; they can't be deleted early.
