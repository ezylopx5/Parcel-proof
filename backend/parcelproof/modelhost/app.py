"""ParcelProof model host. Runs on a Colab GPU behind a Cloudflare quick tunnel.

- POST /detect      Grounding DINO on a batch of JPEG frames
- /api/{chat,...}   authenticated passthrough to the local Ollama (verifier and Strands agent)
- GET  /health      models, device, warm-up state

Every route needs `Authorization: Bearer $MODEL_HOST_TOKEN`. Nothing from a request is written to disk.
Self-contained on purpose: it does not import parcelproof.core, so Colab needs only FastAPI and transformers.
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import io
import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from PIL import Image

log = logging.getLogger("parcelproof.modelhost")

TOKEN = os.environ.get("MODEL_HOST_TOKEN", "")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
DETECTOR_ID = os.environ.get("DETECTOR_MODEL_ID", "IDEA-Research/grounding-dino-base")
VLM_ID = os.environ.get("VLM_MODEL_ID", "qwen3-vl:8b-instruct")
MAX_IMAGES = 16
MAX_IMAGE_BYTES = 4 * 1024 * 1024
OLLAMA_PATHS = {"chat", "generate", "show", "tags", "ps", "version"}  # no pull/delete/create/push

state: dict = {"detector": None, "warm": False, "warm_error": None, "started": time.time()}


def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
    if not TOKEN:
        raise HTTPException(503, "MODEL_HOST_TOKEN is not set on the host")
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied.encode(), TOKEN.encode()):
        raise HTTPException(401, "bad or missing token")


Auth = Annotated[None, Depends(require_token)]


async def _warm_up() -> None:
    """First CUDA calls compile kernels (about 2.5 minutes for the VLM on an L4). Do it before real traffic."""
    try:
        img = Image.new("RGB", (640, 480), (200, 180, 160))
        await asyncio.to_thread(state["detector"].detect, [img], "a box .", 0.3, 0.25)
        buf = io.BytesIO()
        img.save(buf, "JPEG")
        async with httpx.AsyncClient(timeout=600) as client:
            r = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": VLM_ID,
                    "stream": False,
                    "options": {"temperature": 0, "num_predict": 8},
                    "keep_alive": "60m",
                    "messages": [
                        {"role": "user", "content": "Reply with ok.", "images": [base64.b64encode(buf.getvalue()).decode()]}
                    ],
                },
            )
            r.raise_for_status()
        state["warm"] = True
        log.info("warm-up done")
    except Exception as exc:
        state["warm_error"] = f"{type(exc).__name__}: {exc}"[:300]
        log.exception("warm-up failed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    from parcelproof.modelhost.gdino import GroundingDino

    state["detector"] = await asyncio.to_thread(GroundingDino, DETECTOR_ID)
    task = asyncio.create_task(_warm_up())
    yield
    task.cancel()


app = FastAPI(title="ParcelProof model host", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
async def health(_: Auth) -> dict:
    ollama_ok = False
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            ollama_ok = (await client.get(f"{OLLAMA_URL}/api/version")).status_code == 200
    except httpx.HTTPError:
        pass
    det = state["detector"]
    return {
        "ok": det is not None and ollama_ok,
        "detector": DETECTOR_ID,
        "vlm": VLM_ID,
        "device": getattr(det, "device", None),
        "ollama": ollama_ok,
        "warm": state["warm"],
        "warm_error": state["warm_error"],
        "uptime_s": int(time.time() - state["started"]),
    }


@app.post("/detect")
async def detect(
    _: Auth,
    prompt: Annotated[str, Form(max_length=2000)],
    images: Annotated[list[UploadFile], File()],
    box_threshold: Annotated[float, Form(ge=0.05, le=0.95)] = 0.3,
    text_threshold: Annotated[float, Form(ge=0.05, le=0.95)] = 0.25,
) -> dict:
    if not 1 <= len(images) <= MAX_IMAGES:
        raise HTTPException(422, f"send between 1 and {MAX_IMAGES} images")
    decoded: list[Image.Image] = []
    for f in images:
        data = await f.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(413, "image too large")
        try:
            decoded.append(Image.open(io.BytesIO(data)).convert("RGB"))
        except Exception as exc:
            raise HTTPException(422, f"not an image: {f.filename}") from exc
    dets, ms = await asyncio.to_thread(state["detector"].detect, decoded, prompt, box_threshold, text_threshold)
    return {"model": DETECTOR_ID, "detections": dets, "ms": ms}


@app.api_route("/api/{path}", methods=["GET", "POST"])
async def ollama_proxy(path: str, request: Request, _: Auth):
    if path not in OLLAMA_PATHS:
        raise HTTPException(404, "not available through the model host")
    body = await request.body()
    client = httpx.AsyncClient(timeout=httpx.Timeout(300, connect=10))
    upstream = client.build_request(
        request.method, f"{OLLAMA_URL}/api/{path}", content=body,
        headers={"content-type": request.headers.get("content-type", "application/json")},
    )
    resp = await client.send(upstream, stream=True)

    async def relay():
        try:
            async for chunk in resp.aiter_raw():
                yield chunk
        finally:
            await resp.aclose()
            await client.aclose()

    return StreamingResponse(relay(), status_code=resp.status_code,
                             media_type=resp.headers.get("content-type", "application/json"))


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"error": {"code": str(exc.status_code), "message": str(exc.detail)}}, exc.status_code)
