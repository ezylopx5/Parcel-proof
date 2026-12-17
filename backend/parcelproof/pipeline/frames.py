"""Step 3, index frames: decode each segment at `fps`, tag every frame with the guided step it falls in,
score brightness, sharpness (variance of the Laplacian) and a perceptual hash, then keep a small, varied,
sharp set: dark and blurry frames out, near-duplicates out, a cap per step and in total.
Stills always pass. Unselected frame files are deleted to save disk; their scores stay in frames.json."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from bisect import bisect_right
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from parcelproof.core import storage
from parcelproof.pipeline.context import SessionData, read_json, write_json
from parcelproof.pipeline.media import run

SCORE_LONG_SIDE = 640  # scores are computed at this size, so thresholds don't depend on camera resolution
# When the total cap bites, steps earlier in this list keep their frames first.
STEP_PRIORITY = ("flatlay", "empty_box", "unpack", "label", "sealed", "open")
MIN_PER_STEP = 2


# ---------------------------------------------------------------- scoring


def phash(gray: np.ndarray) -> int:
    """64-bit DCT perceptual hash (the classic pHash: 32x32 DCT, top-left 8x8, above-median bits)."""
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    block = cv2.dct(small)[:8, :8].flatten()
    median = np.median(block[1:])  # the DC term would dominate
    value = 0
    for bit in block > median:
        value = (value << 1) | int(bit)
    return value


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def score_image(img: np.ndarray) -> dict[str, Any]:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    h, w = gray.shape[:2]
    scale = SCORE_LONG_SIDE / max(h, w)
    if scale < 1:
        gray = cv2.resize(gray, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    return {
        "brightness": round(float(gray.mean()), 2),
        "sharpness": round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2),
        "phash": phash(gray),
        "width": w,
        "height": h,
    }


# ---------------------------------------------------------------- steps


def step_timeline(events: list[dict[str, Any]]) -> dict[int, list[tuple[int, str]]]:
    """Per segment, the (offset_ms, step) at which each step began."""
    out: dict[int, list[tuple[int, str]]] = {}
    for e in events:
        if e["type"] == "step" and e["step"] and e["offset_ms"] is not None:
            out.setdefault(e["segment"], []).append((int(e["offset_ms"]), e["step"]))
    for marks in out.values():
        marks.sort()
    return out


def step_at(timeline: dict[int, list[tuple[int, str]]], segment: int, t_ms: int) -> str | None:
    marks = timeline.get(segment, [])
    i = bisect_right([m[0] for m in marks], t_ms) - 1
    return marks[i][1] if i >= 0 else None


def skipped_steps(events: list[dict[str, Any]]) -> set[str]:
    return {e["step"] for e in events if e["type"] == "skip" and e["step"]}


# ---------------------------------------------------------------- selection


def _spread(frames: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
    """k frames evenly spread over time."""
    if len(frames) <= k:
        return frames
    idx = np.linspace(0, len(frames) - 1, k).round().astype(int)
    return [frames[i] for i in sorted(set(idx.tolist()))]


def select_frames(frames: list[dict[str, Any]], cfg: dict[str, Any]) -> None:
    """Sets `selected` and `reason` on each video frame, in place."""
    blur_min = float(cfg.get("blur_min", 60))
    bright_min = float(cfg.get("brightness_min", 50))
    dedupe = int(cfg.get("phash_dedupe", 6))
    per_step = int(cfg.get("max_per_step", 12))
    total = int(cfg.get("max_total", 40))

    kept: dict[str, list[dict[str, Any]]] = {}
    for f in sorted(frames, key=lambda f: (f["segment"], f["t_ms"])):
        f["selected"], f["reason"] = False, None
        if f["step"] is None:
            f["reason"] = "no_step"
        elif f["brightness"] < bright_min:
            f["reason"] = "dark"
        elif f["sharpness"] < blur_min:
            f["reason"] = "blurry"
        elif any(hamming(f["phash"], k["phash"]) <= dedupe for k in kept.get(f["step"], [])):
            f["reason"] = "duplicate"
        else:
            kept.setdefault(f["step"], []).append(f)

    for step, fs in kept.items():
        chosen = {id(f) for f in _spread(fs, per_step)}
        for f in fs:
            if id(f) not in chosen:
                f["reason"] = "step_cap"
        kept[step] = [f for f in fs if id(f) in chosen]

    # Total cap: every step first gets a couple of frames, then the rest go by priority.
    order = [s for s in STEP_PRIORITY if s in kept] + [s for s in kept if s not in STEP_PRIORITY]
    budget = total
    granted: dict[str, list[dict[str, Any]]] = {}
    for step in order:
        take = _spread(kept[step], min(MIN_PER_STEP, budget))
        granted[step] = take
        budget -= len(take)
    for step in order:
        if budget <= 0:
            break
        rest = [f for f in kept[step] if f not in granted[step]]
        extra = rest[:budget]
        granted[step] = sorted(granted[step] + extra, key=lambda f: (f["segment"], f["t_ms"]))
        budget -= len(extra)
    for step, fs in kept.items():
        chosen = {id(f) for f in granted.get(step, [])}
        for f in fs:
            if id(f) in chosen:
                f["selected"] = True
            else:
                f["reason"] = "total_cap"


# ---------------------------------------------------------------- run


def index_frames(sess: SessionData, media: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    out_dir = sess.derived_dir
    frames_dir = out_dir / "frames"
    cache = out_dir / "frames.json"
    key = hashlib.sha256(repr((
        [s["sha256_b64"] for s in media["segments"]],
        sorted(cfg.items()),
        [(e["event_id"]) for e in sess.events],
        [c["seq"] for c in sess.stills],
    )).encode()).hexdigest()
    old = read_json(cache)
    if old and old.get("key") == key and all(
        storage.from_data(f["path"]).exists() for f in old["frames"] if f["selected"]
    ):
        return old

    fps = float(cfg.get("fps", 2))
    timeline = step_timeline(sess.events)
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    frames: list[dict[str, Any]] = []
    for seg in media["segments"]:
        with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
            run(["ffmpeg", "-v", "error", "-i", str(storage.from_data(seg["path"])), "-vf", f"fps={fps}",
                 "-q:v", "3", str(Path(tmp) / "%06d.jpg")])
            for n, src in enumerate(sorted(Path(tmp).glob("*.jpg"))):
                t_ms = round(n * 1000 / fps)
                frame_id = f"s{seg['segment']}-{t_ms:07d}"
                img = cv2.imread(str(src))
                if img is None:
                    continue
                dest = frames_dir / f"{frame_id}.jpg"
                shutil.move(str(src), dest)
                frames.append({
                    "frame_id": frame_id,
                    "source": "video",
                    "segment": seg["segment"],
                    "t_ms": t_ms,
                    "playback_ms": round(seg["playback_start_s"] * 1000) + t_ms,
                    "step": step_at(timeline, seg["segment"], t_ms),
                    "path": storage.relative_to_data(dest),
                    **score_image(img),
                })
    select_frames(frames, cfg)
    for f in frames:
        if not f["selected"]:
            storage.from_data(f["path"]).unlink(missing_ok=True)

    for c in sess.stills:
        img = cv2.imread(str(storage.from_data(c["path"])))
        if img is None:
            continue
        frames.append({
            "frame_id": f"still-{c['seq']}",
            "source": "still",
            "segment": c["segment"],
            "t_ms": None,
            "playback_ms": None,
            "step": c["step"],
            "path": c["path"],
            "seq": c["seq"],
            "selected": True,
            "reason": None,
            **score_image(img),
        })
    for f in frames:
        f["phash"] = f"{f['phash']:016x}"
    result = {"key": key, "fps": fps, "frames": frames}
    write_json(cache, result)
    return result


def phash_of(frame: dict[str, Any]) -> int:
    return int(frame["phash"], 16)
