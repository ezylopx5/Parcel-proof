# ADR-004: Local ECDSA P-256 signing key instead of KMS

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** The report must be signed and checkable in the browser.
- **Decision:** `cryptography` creates an ECDSA P-256 key once, stored outside the repo in `~/.parcelproof/signing_key.pem` (mode 600). The worker signs the exact bytes of `manifest.json` (SHA-256). The signature is stored as raw r‖s (64 bytes, base64), which WebCrypto verifies directly. The public key is committed at `keys/signing-public.pem` and its fingerprint is printed in the README.
- **Alternatives:** Ed25519 (patchier WebCrypto support on older Android); KMS (needs an AWS account).
- **Consequences:** Anyone with access to the Mac could re-sign. Publishing the public key in git anchors verification to the repo. KMS is the production upgrade.
