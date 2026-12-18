"""HTTP client for the Colab model host (parcelproof.modelhost) behind its Cloudflare tunnel.

Only JPEG frames and crops are sent. Every request carries the bearer token. Connection problems,
timeouts and 5xx answers (including Cloudflare's 52x/530 when the tunnel is down) raise
ModelHostUnavailable, so the worker re-queues the job instead of failing the case.
"""

from __future__ import annotations

import base64
from typing import Any

import httpx

from parcelproof.core.config import load_pipeline_config, settings
from parcelproof.providers.base import (
    CropAnswer,
    FlatlayAnswer,
    ModelHostRejected,
    ModelHostUnavailable,
    ProductAnswer,
    RawDetection,
)


class ModelHostClient:
    def __init__(self, url: str | None = None, token: str | None = None, timeout_s: float | None = None):
        s = settings()
        self.url = (url if url is not None else s.model_host_url).rstrip("/")
        self.token = token if token is not None else s.model_host_token
        cfg = load_pipeline_config().section("model_host")
        self.timeout_s = timeout_s or float(cfg.get("request_timeout_s", 90))
        self.health_timeout_s = float(cfg.get("health_timeout_s", 10))
        if not self.url or not self.token:
            raise ModelHostUnavailable("MODEL_HOST_URL and MODEL_HOST_TOKEN are not set (scripts/set_model_host.sh)")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def _check(self, r: httpx.Response) -> httpx.Response:
        if r.status_code in (401, 403):
            raise ModelHostRejected("the model host rejected MODEL_HOST_TOKEN")
        if r.status_code >= 500 or r.status_code in (404, 408, 429):
            # 404 here means the tunnel answers but the host app isn't mounted yet; 52x/530 is Cloudflare.
            raise ModelHostUnavailable(f"model host answered {r.status_code}")
        if r.status_code >= 400:
            raise ModelHostRejected(f"model host refused the request ({r.status_code}): {r.text[:200]}")
        return r

    def health(self) -> dict:
        try:
            r = httpx.get(f"{self.url}/health", headers=self._headers(), timeout=self.health_timeout_s)
        except httpx.HTTPError as exc:
            raise ModelHostUnavailable(f"model host unreachable: {type(exc).__name__}") from exc
        return self._check(r).json()

    def require_ready(self) -> dict:
        h = self.health()
        if not h.get("ok") or not h.get("warm"):
            raise ModelHostUnavailable("model host is up but not ready (models loading or warming up)")
        return h

    def post_detect(self, images: list[bytes], prompt: str, box_threshold: float, text_threshold: float) -> dict:
        files = [("images", (f"frame{i}.jpg", data, "image/jpeg")) for i, data in enumerate(images)]
        form = {"prompt": prompt, "box_threshold": str(box_threshold), "text_threshold": str(text_threshold)}
        try:
            r = httpx.post(f"{self.url}/detect", headers=self._headers(), data=form, files=files, timeout=self.timeout_s)
        except httpx.HTTPError as exc:
            raise ModelHostUnavailable(f"detect request failed: {type(exc).__name__}") from exc
        return self._check(r).json()

    def post_chat(self, body: dict[str, Any], timeout_s: float) -> dict:
        """Ollama's /api/chat through the host. A per-call timeout raises httpx.TimeoutException, which the
        verifier turns into `unsure`; a dead tunnel raises ModelHostUnavailable so the job waits."""
        try:
            r = httpx.post(f"{self.url}/api/chat", headers=self._headers(), json=body, timeout=timeout_s)
        except httpx.TimeoutException:
            raise
        except httpx.HTTPError as exc:
            raise ModelHostUnavailable(f"chat request failed: {type(exc).__name__}") from exc
        return self._check(r).json()


class ModelHostDetector:
    """Grounding DINO on the model host."""

    def __init__(self, client: ModelHostClient | None = None):
        self.client = client or ModelHostClient()
        self.model_id = load_pipeline_config().section("detector").get("model_id", "grounding-dino")

    def detect(
        self, images: list[bytes], prompt: str, box_threshold: float, text_threshold: float
    ) -> list[list[RawDetection]]:
        body = self.client.post_detect(images, prompt, box_threshold, text_threshold)
        per_image = body.get("detections", [])
        if len(per_image) != len(images):
            raise ModelHostRejected(f"expected {len(images)} detection lists, got {len(per_image)}")
        return [
            [RawDetection(str(d["label"]), float(d["score"]), tuple(float(v) for v in d["box"])) for d in dets]
            for dets in per_image
        ]


class ModelHostVerifier:
    """qwen3-vl in Ollama on the model host. Model failures (timeout, invalid JSON) give `unsure`;
    only an unreachable host raises, so the job waits instead of signing a report full of guesses."""

    def __init__(self, client: ModelHostClient | None = None):
        from parcelproof.pipeline import prompts

        self._prompts = prompts
        self.client = client or ModelHostClient()
        cfg = load_pipeline_config().section("verifier")
        self.model_id = cfg.get("model_id", "qwen3-vl:8b-instruct")
        self.timeout_s = float(cfg.get("timeout_s", 60))
        self.options = {"temperature": float(cfg.get("temperature", 0)), "num_predict": int(cfg.get("num_predict", 400))}

    def _chat(self, messages: list[dict[str, Any]], schema: dict[str, Any]) -> str:
        body = {"model": self.model_id, "messages": messages, "format": schema, "stream": False, "options": self.options}
        return str(self.client.post_chat(body, self.timeout_s).get("message", {}).get("content", ""))

    def check_crop(self, crop_jpeg: bytes, item: dict) -> CropAnswer:
        p = self._prompts
        try:
            text = self._chat(p.crop_messages(item, base64.b64encode(crop_jpeg).decode()), p.CROP_SCHEMA)
        except httpx.TimeoutException:
            return CropAnswer("unsure", error="timeout")
        except ModelHostRejected as exc:
            return CropAnswer("unsure", error=f"rejected: {exc}"[:120])
        return p.parse_crop(text)

    def check_product(self, image_jpeg: bytes, product: dict) -> ProductAnswer:
        p = self._prompts
        try:
            text = self._chat(p.product_messages(product, base64.b64encode(image_jpeg).decode()), p.PRODUCT_SCHEMA)
        except httpx.TimeoutException:
            return ProductAnswer("unsure", error="timeout")
        except ModelHostRejected as exc:
            return ProductAnswer("unsure", error=f"rejected: {exc}"[:120])
        return p.parse_product(text)

    def check_flatlay(self, still_jpeg: bytes, items: list[dict]) -> FlatlayAnswer:
        p = self._prompts
        unsure = {i["item_id"]: "unsure" for i in items}
        try:
            text = self._chat(p.flatlay_messages(items, base64.b64encode(still_jpeg).decode()), p.flatlay_schema(items))
        except httpx.TimeoutException:
            return FlatlayAnswer(unsure, error="timeout")
        except ModelHostRejected as exc:
            return FlatlayAnswer(unsure, error=f"rejected: {exc}"[:120])
        return p.parse_flatlay(text, items)
