"""HTTP client for the Colab model host (parcelproof.modelhost) behind its Cloudflare tunnel.

Only JPEG frames and crops are sent. Every request carries the bearer token. Connection problems,
timeouts and 5xx answers (including Cloudflare's 52x/530 when the tunnel is down) raise
ModelHostUnavailable, so the worker re-queues the job instead of failing the case.
"""

from __future__ import annotations

import httpx

from parcelproof.core.config import load_pipeline_config, settings
from parcelproof.providers.base import ModelHostRejected, ModelHostUnavailable, RawDetection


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
