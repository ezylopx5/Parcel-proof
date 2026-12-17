# ADR-005: qwen3-vl:8b-instruct in Ollama for both the verifier and the agent

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** The verifier needs vision; the Strands agent needs reliable tool calling and typed output. The benchmark (section 16) tested four variants.
- **Decision:** One Ollama model, `qwen3-vl:8b-instruct`, on the Colab GPU. The verifier calls Ollama's chat API with a JSON schema in `format`, temperature 0 and a `num_predict` cap. The agent uses Strands' `OllamaModel` with the same model.
- **Alternatives:**
  - `qwen3-vl:2b` (the default "thinking" tag): ignores thinking-off when tools are present and never calls a tool, so Strands fails.
  - `qwen3-vl:4b-instruct`: tool calls worked, but its flat-lay JSON ran away unterminated and its agent text invented a reason.
  - `qwen2.5vl:3b`: Ollama lists vision only, no tools.
- **Consequences:** About 7.5 GB of GPU memory. Small models still answer "unsure" where "no" is right, which lands safely in inconclusive. The verifier returns `unsure` on any error, timeout or invalid JSON.
