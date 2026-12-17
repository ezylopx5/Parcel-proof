"""Step 6, detect: Grounding DINO, prompted with the order's item phrases, on the unpack, flat-lay and
empty-box frames plus the stills. Each box is mapped back to a manifest item; boxes that match no item,
or that cover most of the frame for an item that isn't large, are dropped; overlapping boxes for the same
item are merged (NMS). These are candidates only: the verifier (M3) must confirm them.

Raw answers are cached per session, keyed by the exact image bytes, prompt and model, and fetched at a
low threshold, so a threshold sweep re-filters locally instead of calling the GPU again.
"""

from __future__ import annotations

import hashlib
import time
from collections import defaultdict
from typing import Any

import cv2

from parcelproof.core import storage
from parcelproof.pipeline.context import SessionData, read_json, write_json
from parcelproof.providers.base import Detector, RawDetection

DETECT_STEPS = ("unpack", "flatlay", "empty_box")
REQUEST_THRESHOLD_FLOOR = 0.2


def normalize_phrase(text: str) -> str:
    return " ".join(text.lower().replace(".", " ").split())


def build_prompt(items: list[dict[str, Any]]) -> tuple[str, dict[str, str]]:
    """`room heater . space heater . remote control .` and phrase -> item_id."""
    phrase_to_item: dict[str, str] = {}
    for item in items:
        for phrase in item.get("phrases") or [item["name"]]:
            p = normalize_phrase(phrase)
            if p and p not in phrase_to_item:
                phrase_to_item[p] = item["item_id"]
    return " . ".join(phrase_to_item) + " .", phrase_to_item


def match_item(label: str, phrase_to_item: dict[str, str]) -> str | None:
    """Map a detector label (a span of the prompt) to one item, or None if it matches none or several."""
    lab = normalize_phrase(label)
    if lab in phrase_to_item:
        return phrase_to_item[lab]
    tokens = set(lab.split())
    best: dict[str, float] = {}
    for phrase, item_id in phrase_to_item.items():
        words = phrase.split()
        score = len(tokens & set(words)) / len(words)
        best[item_id] = max(best.get(item_id, 0.0), score)
    ranked = sorted(best.items(), key=lambda kv: -kv[1])
    if not ranked or ranked[0][1] < 0.5:
        return None
    if len(ranked) > 1 and ranked[1][1] == ranked[0][1]:
        return None  # ambiguous between two items
    return ranked[0][0]


def iou(a: list[float], b: list[float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def nms(dets: list[dict[str, Any]], iou_threshold: float) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for d in sorted(dets, key=lambda d: -d["score"]):
        if all(iou(d["box"], k["box"]) < iou_threshold for k in kept):
            kept.append(d)
    return kept


def postprocess(
    raw: list[RawDetection], width: int, height: int, phrase_to_item: dict[str, str],
    items_by_id: dict[str, dict[str, Any]], cfg: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    box_threshold = float(cfg.get("box_threshold", 0.3))
    max_area = float(cfg.get("max_box_area_frac", 0.6))
    dropped = {"below_threshold": 0, "no_item": 0, "too_large": 0}
    per_item: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in raw:
        if r.score < box_threshold:
            dropped["below_threshold"] += 1
            continue
        item_id = match_item(r.label, phrase_to_item)
        if item_id is None:
            dropped["no_item"] += 1
            continue
        x0, y0, x1, y1 = r.box
        box = [max(0.0, min(1.0, v)) for v in (x0 / width, y0 / height, x1 / width, y1 / height)]
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        area = (box[2] - box[0]) * (box[3] - box[1])
        if area > max_area and items_by_id[item_id].get("size_class") != "large":
            dropped["too_large"] += 1
            continue
        per_item[item_id].append({"item_id": item_id, "label": r.label, "score": round(r.score, 4),
                                  "box": [round(v, 4) for v in box]})
    iou_threshold = float(cfg.get("nms_iou", 0.5))
    out = [d for dets in per_item.values() for d in nms(dets, iou_threshold)]
    return sorted(out, key=lambda d: (d["item_id"], -d["score"])), dropped


def encode_for_detector(path: str, max_px: int) -> tuple[bytes, int, int]:
    img = cv2.imread(str(storage.from_data(path)))
    if img is None:
        raise ValueError(f"unreadable frame {path}")
    h, w = img.shape[:2]
    scale = max_px / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError(f"could not encode {path}")
    return buf.tobytes(), img.shape[1], img.shape[0]


def run_detection(
    sess: SessionData, frames: list[dict[str, Any]], items: list[dict[str, Any]], detector: Detector,
    detector_cfg: dict[str, Any], host_cfg: dict[str, Any],
) -> dict[str, Any]:
    prompt, phrase_to_item = build_prompt(items)
    items_by_id = {i["item_id"]: i for i in items}
    text_threshold = float(detector_cfg.get("text_threshold", 0.25))
    request_threshold = min(float(detector_cfg.get("box_threshold", 0.3)), REQUEST_THRESHOLD_FLOOR)
    batch = int(host_cfg.get("detect_batch", 8))
    max_px = int(host_cfg.get("frame_max_px", 1280))
    model_id = getattr(detector, "model_id", "detector")

    cache_path = sess.derived_dir / "detect_cache.json"
    cache: dict[str, Any] = read_json(cache_path) or {}
    query_key = hashlib.sha256(f"{model_id}|{prompt}|{text_threshold}|{request_threshold}".encode()).hexdigest()[:16]

    targets = [f for f in frames if f["selected"] and f["step"] in DETECT_STEPS]
    encoded: dict[str, tuple[bytes, int, int, str]] = {}
    for f in targets:
        data, w, h = encode_for_detector(f["path"], max_px)
        encoded[f["frame_id"]] = (data, w, h, f"{hashlib.sha256(data).hexdigest()[:24]}:{query_key}")

    todo = [fid for fid, (_, _, _, key) in encoded.items() if key not in cache]
    started = time.perf_counter()
    requests = 0
    for i in range(0, len(todo), batch):
        ids = todo[i : i + batch]
        answers = detector.detect([encoded[fid][0] for fid in ids], prompt, request_threshold, text_threshold)
        requests += 1
        for fid, dets in zip(ids, answers, strict=True):
            cache[encoded[fid][3]] = [[d.label, d.score, list(d.box)] for d in dets]
        write_json(cache_path, cache)  # keep progress if the host drops mid-way
    elapsed_ms = round((time.perf_counter() - started) * 1000)

    per_frame: dict[str, list[dict[str, Any]]] = {}
    dropped_total: dict[str, int] = defaultdict(int)
    for f in targets:
        data, w, h, key = encoded[f["frame_id"]]
        raw = [RawDetection(lbl, float(score), tuple(box)) for lbl, score, box in cache[key]]
        dets, dropped = postprocess(raw, w, h, phrase_to_item, items_by_id, detector_cfg)
        per_frame[f["frame_id"]] = dets
        for k, v in dropped.items():
            dropped_total[k] += v

    step_of = {f["frame_id"]: f["step"] for f in targets}
    summary: dict[str, Any] = {}
    for item in items:
        hits = [(fid, d) for fid, dets in per_frame.items() for d in dets if d["item_id"] == item["item_id"]]
        counts = defaultdict(int)
        for fid, _ in hits:
            counts[fid] += 1
        best = max(hits, key=lambda h: h[1]["score"], default=None)
        summary[item["item_id"]] = {
            "frames_with_box": sorted(counts),
            "steps_with_box": sorted({step_of[fid] for fid in counts}),
            "max_boxes_in_one_frame": max(counts.values(), default=0),
            "best": {"frame_id": best[0], **best[1]} if best else None,
        }
    return {
        "model_id": model_id,
        "prompt": prompt,
        "box_threshold": float(detector_cfg.get("box_threshold", 0.3)),
        "text_threshold": text_threshold,
        "frames_sent": len(targets),
        "requests": requests,
        "cached_frames": len(targets) - len(todo),
        "detect_ms": elapsed_ms,
        "dropped": dict(dropped_total),
        "frames": per_frame,
        "items": summary,
    }
