"""End-to-end check of the Colab model host from the Mac: health, auth, detection, a verifier call and a
Strands agent tool call, all through the tunnel.

Usage: backend/.venv/bin/python scripts/check_model_host.py [image.jpg]
Reads MODEL_HOST_URL and MODEL_HOST_TOKEN from .env.
"""

import io
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import httpx
import ollama
from PIL import Image

from parcelproof.core.config import load_pipeline_config, settings

SAMPLE_URL = "http://images.cocodataset.org/val2017/000000039769.jpg"  # two cats, two remote controls


def load_image(arg: str | None) -> bytes:
    if arg:
        return Path(arg).read_bytes()
    cache = settings().data_dir / "fixtures" / "coco-39769.jpg"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(httpx.get(SAMPLE_URL, timeout=30).content)
    return cache.read_bytes()


def main() -> int:
    s = settings()
    if not s.model_host_url or not s.model_host_token:
        print("MODEL_HOST_URL / MODEL_HOST_TOKEN missing from .env")
        return 2
    cfg = load_pipeline_config()
    headers = {"Authorization": f"Bearer {s.model_host_token}"}
    ok = True

    r = httpx.get(f"{s.model_host_url}/health", timeout=15)
    print(f"[auth]   no token -> HTTP {r.status_code} (want 401)")
    ok &= r.status_code == 401

    r = httpx.get(f"{s.model_host_url}/health", headers=headers, timeout=15)
    health = r.json()
    print(f"[health] {json.dumps(health)}")
    ok &= bool(health.get("ok")) and bool(health.get("warm"))

    img_bytes = load_image(sys.argv[1] if len(sys.argv) > 1 else None)
    t = time.perf_counter()
    r = httpx.post(
        f"{s.model_host_url}/detect",
        headers=headers,
        data={"prompt": "a cat . a remote control .", "box_threshold": "0.3", "text_threshold": "0.25"},
        files=[("images", ("f.jpg", img_bytes, "image/jpeg"))],
        timeout=90,
    )
    dets = r.json()["detections"][0]
    print(f"[detect] {len(dets)} boxes in {time.perf_counter() - t:.1f}s round trip "
          f"(GPU {r.json()['ms']} ms): {[(d['label'], d['score']) for d in dets]}")
    ok &= any("remote" in d["label"] for d in dets)

    remote = max((d for d in dets if "remote" in d["label"]), key=lambda d: d["score"])
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    x0, y0, x1, y1 = remote["box"]
    crop = img.crop((max(0, x0 - 10), max(0, y0 - 10), x1 + 10, y1 + 10))
    buf = io.BytesIO()
    crop.save(buf, "JPEG", quality=90)
    client = ollama.Client(host=s.model_host_url, headers=headers, timeout=120)
    schema = {"type": "object", "properties": {"answer": {"type": "string", "enum": ["yes", "no", "unsure"]},
                                                "reason": {"type": "string"}}, "required": ["answer", "reason"]}
    t = time.perf_counter()
    resp = client.chat(
        model=cfg.section("verifier")["model_id"], format=schema,
        options={"temperature": 0, "num_predict": 200},
        messages=[{"role": "user", "content": "Is this a remote control? Reply as JSON.", "images": [buf.getvalue()]}],
    )
    answer = json.loads(resp.message.content)
    print(f"[verify] {answer} in {time.perf_counter() - t:.1f}s")
    ok &= answer.get("answer") == "yes"

    from strands import Agent, tool
    from strands.models.ollama import OllamaModel

    calls = []

    @tool
    def get_case(case_id: str) -> dict:
        """Return the item statuses for a case."""
        calls.append(case_id)
        return {"case_id": case_id, "items": {"heater": "observed", "remote": "not_observed"}}

    agent_cfg = cfg.section("agent")
    model = OllamaModel(host=s.model_host_url, model_id=agent_cfg["model_id"],
                        temperature=agent_cfg["temperature"], max_tokens=400,
                        ollama_client_args={"headers": headers, "timeout": 120})
    agent = Agent(model=model, tools=[get_case], callback_handler=None,
                  system_prompt="Item statuses come only from tools. Never change them.")
    t = time.perf_counter()
    result = agent("Call get_case for case C1 and tell me the remote's status in one sentence.")
    print(f"[agent]  tool calls {calls}; reply: {str(result).strip()[:160]!r} in {time.perf_counter() - t:.1f}s")
    ok &= calls == ["C1"]

    print("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
