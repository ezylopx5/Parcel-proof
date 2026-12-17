# ADR-011: Colab GPU as a stateless model host

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** The Mac has 8 GB of RAM and little free disk, which forced tiny models and strictly sequential loading. The user has a Colab GPU runtime.
- **Decision:** A notebook in the repo (`colab/model_host.ipynb`) installs Ollama, pulls `qwen3-vl:8b-instruct`, loads Grounding DINO Base, starts `parcelproof.modelhost` (a small FastAPI app) and opens a Cloudflare quick tunnel. It prints `MODEL_HOST_URL` and `MODEL_HOST_TOKEN` for the Mac's `.env`. Endpoints: `GET /health`, `POST /detect` (Grounding DINO), and `/api/{chat,generate,show,tags,ps,version}` passed through to Ollama. The verifier and the Strands agent both use that passthrough, so every prompt lives on the Mac, versioned with the pipeline; the host holds no prompts or rules. Model management routes (pull, delete, create) are not exposed. Every request needs the bearer token. The Mac worker sends frames and crops only (JPEG); evidence files, the database and the signing key never leave the Mac.
- **Alternatives:** Models on the Mac (too slow and tight in 8 GB); a paid GPU cloud (costs money); running the whole worker on Colab (evidence would leave the Mac and the signing key would need to move).
- **Consequences:**
  - The tunnel URL changes every Colab session, so the README covers updating `.env`.
  - The first image call after a restart takes about 2.5 minutes while CUDA compiles, so the notebook sends a warm-up call.
  - If Colab disconnects mid-job, the job goes back to the queue and waits for the host without using up an attempt; detection and verifier answers already received are cached, so the retry only redoes what's missing. A single verifier call that times out or returns invalid JSON counts as `unsure`. *(Amended 17 Dec, M3: the first draft also turned a dead tunnel into `unsure`, which would sign a report full of inconclusive items that can never be re-run.)*
  - Colab is Google compute, not AWS. The AWS parts stay Strands and Cedar, and the write-up says so.
  - Unboxing frames go to the user's own Colab runtime; the privacy notice says so.
