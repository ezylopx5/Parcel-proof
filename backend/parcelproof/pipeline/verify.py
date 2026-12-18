"""Second opinion on the detector's boxes: the verifier (qwen3-vl on the model host) looks at crops.

Per item, the top `crops_per_item` boxes are checked, flat-lay first (the still, then flat-lay frames, then
empty-box and unpack frames), highest detector score first within each group. For an item expected more
than once, every box in the frame where the detector saw the most of it is checked too, so the quantity
seen can be counted. One more call asks about the whole expected list on the best flat-lay still.

Answers are cached per crop image, item description, model and prompt version, so a re-run (or a threshold
sweep in the golden runner) only calls the model for crops it hasn't seen. Fallback `unsure` answers
(timeouts, invalid output) are not cached.
"""

from __future__ import annotations

import hashlib
import re
import time
from typing import Any

import cv2
import numpy as np

from parcelproof.core import storage
from parcelproof.pipeline.binding import read_text
from parcelproof.pipeline.context import SessionData, read_json, write_json
from parcelproof.pipeline.prompts import PRODUCT_PROMPT_VERSION, PROMPT_VERSION, describe, describe_product
from parcelproof.providers.base import CropAnswer, FlatlayAnswer, ProductAnswer, Verifier

STEP_RANK = {"flatlay": 1, "empty_box": 2, "unpack": 3}


def crop_rank(frame: dict[str, Any], det: dict[str, Any]) -> tuple[int, float]:
    group = 0 if frame["source"] == "still" and frame["step"] == "flatlay" else STEP_RANK.get(frame["step"], 4)
    return group, -det["score"]


def pick_crops(
    item: dict[str, Any], per_frame: dict[str, list[dict[str, Any]]], frames_by_id: dict[str, dict[str, Any]], n: int
) -> list[tuple[str, dict[str, Any]]]:
    hits = [(fid, d) for fid, dets in per_frame.items() for d in dets if d["item_id"] == item["item_id"]]
    hits.sort(key=lambda h: crop_rank(frames_by_id[h[0]], h[1]))
    picks = hits[:n]
    qty = int(item.get("quantity", 1))
    if qty > 1 and hits:
        counts: dict[str, int] = {}
        for fid, _ in hits:
            counts[fid] = counts.get(fid, 0) + 1
        best_fid = min(counts, key=lambda f: (-counts[f], crop_rank(frames_by_id[f], {"score": 0})[0], f))
        for h in hits:
            if h[0] == best_fid and h not in picks and sum(1 for p in picks if p[0] == best_fid) < qty + 1:
                picks.append(h)
    return picks


def crop_jpeg(path: str, box: list[float], pad: float, max_px: int, min_px: int) -> bytes:
    """Box (fractions of the frame) padded by `pad` of its size on each side, clamped to the frame, scaled so
    the long side is between min_px and max_px."""
    img = cv2.imread(str(storage.from_data(path)))
    if img is None:
        raise ValueError(f"unreadable frame {path}")
    h, w = img.shape[:2]
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    x0, x1 = max(0.0, x0 - pad * bw), min(1.0, x1 + pad * bw)
    y0, y1 = max(0.0, y0 - pad * bh), min(1.0, y1 + pad * bh)
    px0, py0 = int(x0 * w), int(y0 * h)
    px1, py1 = max(px0 + 1, round(x1 * w)), max(py0 + 1, round(y1 * h))
    crop = img[py0:py1, px0:px1]
    return encode(crop, max_px, min_px)


def encode(img: Any, max_px: int, min_px: int = 0) -> bytes:
    long_side = max(img.shape[:2])
    scale = 1.0
    if long_side > max_px:
        scale = max_px / long_side
    elif min_px and long_side < min_px:
        scale = min_px / long_side
    if scale != 1.0:
        interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        img = cv2.resize(img, (max(1, round(img.shape[1] * scale)), max(1, round(img.shape[0] * scale))),
                         interpolation=interp)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError("could not encode crop")
    return buf.tobytes()


def best_flatlay_frame(frames: list[dict[str, Any]]) -> dict[str, Any] | None:
    flat = [f for f in frames if f["selected"] and f["step"] == "flatlay"]
    stills = [f for f in flat if f["source"] == "still"]
    pool = stills or flat
    return max(pool, key=lambda f: f["sharpness"], default=None)


def _sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()[:24]


def run_verification(
    sess: SessionData, frames: list[dict[str, Any]], detections: dict[str, Any], items: list[dict[str, Any]],
    verifier: Verifier, cfg: dict[str, Any],
) -> dict[str, Any]:
    n = int(cfg.get("crops_per_item", 3))
    pad = float(cfg.get("crop_pad", 0.15))
    max_px = int(cfg.get("crop_max_px", 768))
    min_px = int(cfg.get("crop_min_px", 256))
    flat_px = int(cfg.get("flatlay_max_px", 1280))
    model_id = getattr(verifier, "model_id", "verifier")

    cache_path = sess.derived_dir / "verify_cache.json"
    cache: dict[str, Any] = read_json(cache_path) or {}
    frames_by_id = {f["frame_id"]: f for f in frames}
    calls = cached = 0
    started = time.perf_counter()

    per_item: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        checks = []
        for fid, det in pick_crops(item, detections["frames"], frames_by_id, n):
            frame = frames_by_id[fid]
            jpeg = crop_jpeg(frame["path"], det["box"], pad, max_px, min_px)
            key = f"crop|{model_id}|{PROMPT_VERSION}|{_sha(describe(item))}|{_sha(jpeg)}"
            if key in cache:
                ans = CropAnswer(**cache[key])
                cached += 1
            else:
                ans = verifier.check_crop(jpeg, item)
                calls += 1
                if ans.error is None:
                    cache[key] = {"answer": ans.answer, "object_seen": ans.object_seen, "reason": ans.reason}
                    write_json(cache_path, cache)
            playback_ms = frame.get("playback_ms")
            checks.append({
                "frame_id": fid, "step": frame["step"], "source": frame["source"],
                "t": round(playback_ms / 1000, 1) if playback_ms is not None else None,
                "box": det["box"], "det_score": det["score"], "label": det["label"],
                "verifier": ans.answer, "object_seen": ans.object_seen, "reason": ans.reason, "error": ans.error,
            })
        per_item[item["item_id"]] = checks

    flatlay = None
    still = best_flatlay_frame(frames)
    if still is not None:
        img = cv2.imread(str(storage.from_data(still["path"])))
        jpeg = encode(img, flat_px)
        key = f"flatlay|{model_id}|{PROMPT_VERSION}|{_sha('|'.join(describe(i) for i in items))}|{_sha(jpeg)}"
        if key in cache:
            fa = FlatlayAnswer(cache[key]["answers"], tuple(cache[key]["objects_seen"]))
            cached += 1
        else:
            fa = verifier.check_flatlay(jpeg, items)
            calls += 1
            if fa.error is None:
                cache[key] = {"answers": fa.answers, "objects_seen": list(fa.objects_seen)}
                write_json(cache_path, cache)
        flatlay = {"frame_id": still["frame_id"], "answers": fa.answers, "objects_seen": list(fa.objects_seen),
                   "error": fa.error}

    return {
        "model_id": model_id,
        "prompt_version": PROMPT_VERSION,
        "calls": calls,
        "cached": cached,
        "verify_ms": round((time.perf_counter() - started) * 1000),
        "items": per_item,
        "flatlay": flatlay,
    }


# ---------------------------------------------------------------- main-product check (P1)

_FOLD = str.maketrans("OISBZ", "01582")  # the same OCR misreads binding.py tolerates


def _norm(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper()).translate(_FOLD)


def model_in_text(text: str, model_number: str | None) -> bool | None:
    """Whether the listed model number appears in the text; None when there is no model number or no text."""
    if not model_number or not text.strip():
        return None
    m = _norm(model_number)
    return bool(m) and m in _norm(text)


def main_item(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((i for i in items if i.get("critical")), items[0] if items else None)


def run_product_check(
    sess: SessionData, frames: list[dict[str, Any]], verification: dict[str, Any], items: list[dict[str, Any]],
    product: dict[str, Any], verifier: Verifier, cfg: dict[str, Any],
) -> dict[str, Any] | None:
    """One verifier call on the clearest view of the main item (its confirmed crop, else the flat-lay still),
    plus Tesseract on the same image. Returns None when there is nothing to look at."""
    check = getattr(verifier, "check_product", None)
    item = main_item(items)
    if check is None or item is None:
        return None
    frames_by_id = {f["frame_id"]: f for f in frames}
    confirmed = [c for c in verification["items"].get(item["item_id"], []) if c["verifier"] == "yes"]
    if confirmed:
        c = confirmed[0]
        jpeg = crop_jpeg(frames_by_id[c["frame_id"]]["path"], c["box"], 0.25, int(cfg.get("crop_max_px", 768)),
                         int(cfg.get("crop_min_px", 256)))
        frame_id, source = c["frame_id"], "crop"
    else:
        still = best_flatlay_frame(frames)
        if still is None:
            return None
        jpeg = encode(cv2.imread(str(storage.from_data(still["path"]))), int(cfg.get("flatlay_max_px", 1280)))
        frame_id, source = still["frame_id"], "flatlay"

    model_id = getattr(verifier, "model_id", "verifier")
    cache_path = sess.derived_dir / "verify_cache.json"
    cache: dict[str, Any] = read_json(cache_path) or {}
    key = f"product|{model_id}|{PRODUCT_PROMPT_VERSION}|{_sha(describe_product(product))}|{_sha(jpeg)}"
    calls = 0
    if key in cache:
        ans = ProductAnswer(**cache[key])
    else:
        ans = check(jpeg, product)
        calls = 1
        if ans.error is None:
            cache[key] = {"answer": ans.answer, "product_seen": ans.product_seen, "text_seen": ans.text_seen,
                          "reason": ans.reason}
            write_json(cache_path, cache)
    ocr = read_text(cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR))
    ocr = " ".join(ocr.split())[:300]
    return {
        "item_id": item["item_id"], "frame_id": frame_id, "source": source, "calls": calls,
        "answer": ans.answer, "product_seen": ans.product_seen, "text_seen": ans.text_seen, "reason": ans.reason,
        "error": ans.error, "ocr_text": ocr,
        "model_in_text": model_in_text(f"{ans.text_seen} {ocr}", product.get("model_number")),
    }
