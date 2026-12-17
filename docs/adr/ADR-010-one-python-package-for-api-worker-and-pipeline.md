# ADR-010: One Python package for API, worker and pipeline

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** The cloud brief split API, receipt Lambda and worker into separate deployables.
- **Decision:** One `uv` project in `backend/` with the package `parcelproof` (`core`, `api`, `worker`, `pipeline`, `providers`, `agent`, `modelhost`). Torch and transformers sit in an optional `modelhost` extra that only Colab installs, so the Mac, tests and CI never need them.
- **Consequences:** One venv, one lockfile, shared Pydantic models on both sides of the tunnel.
