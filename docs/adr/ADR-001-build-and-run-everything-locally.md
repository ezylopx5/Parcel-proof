# ADR-001: Build and run everything locally

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** The budget is ₹0. The rules score local builds the same as cloud ones and need no AWS account. The judges watch a video; there is no live demo.
- **Decision:** One Mac runs the web app, API, worker, database and evidence store. No cloud deploy. (Amended by ADR-011: the models run on a Colab GPU.)
- **Alternatives:** AWS Free Tier (needs an account and card, and Bedrock and GPU instances aren't free). LocalStack (needs Docker or Finch, too heavy for 8 GB RAM and a nearly full disk).
- **Consequences:** No public link, so the README must make local setup easy. The models run on a Colab GPU instead of the Mac (ADR-011). Evidence is "locally verified", not cloud-anchored. The cloud design becomes the documented production path in the write-up.
