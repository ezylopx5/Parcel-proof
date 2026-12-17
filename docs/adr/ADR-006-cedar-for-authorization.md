# ADR-006: Cedar for authorization

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** Two roles and per-order ownership, plus a hard rule that the agent can only read. A second visible AWS open-source component strengthens the "Built on AWS" criterion.
- **Decision:** All access checks go through `cedarpy` with policies in `policies/parcelproof.cedar`, so every route and every agent tool call asks Cedar. Decisions and the policy IDs that matched are written to the audit log, and the reviewer's case page shows them.
- **Alternatives:** Plain Python `if` checks (works, but hides the rules and adds nothing for the judges).
- **Consequences:** One small Rust-backed wheel. Policies get their own unit tests.
