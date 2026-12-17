"""Annotated stills: boxes and item names drawn on copies of the flat-lay stills and each item's best frame.
Green: the verifier confirmed the box. Red: the verifier said it is something else. Amber: not checked, or
the verifier couldn't tell."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2

from parcelproof.core import storage

# BGR
COLORS = {"candidate": (0, 176, 255), "verified": (60, 170, 40), "rejected": (60, 60, 220)}


def draw(src: Path, boxes: list[tuple[list[float], str, str]], dest: Path) -> None:
    img = cv2.imread(str(src))
    if img is None:
        raise ValueError(f"unreadable image {src}")
    h, w = img.shape[:2]
    thick = max(2, round(max(h, w) / 320))
    font_scale = max(0.5, max(h, w) / 1400)
    for box, text, kind in boxes:
        color = COLORS.get(kind, COLORS["candidate"])
        x0, y0, x1, y1 = (round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h))
        cv2.rectangle(img, (x0, y0), (x1, y1), color, thick)
        (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thick)
        ty = max(y0, th + base + 4)
        cv2.rectangle(img, (x0, ty - th - base - 4), (x0 + tw + 8, ty), color, -1)
        cv2.putText(img, text, (x0 + 4, ty - base - 2), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255),
                    max(1, thick - 1), cv2.LINE_AA)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dest), img, [cv2.IMWRITE_JPEG_QUALITY, 88])


def box_key(frame_id: str, item_id: str, box: list[float]) -> tuple[str, str, tuple[float, ...]]:
    return frame_id, item_id, tuple(round(v, 4) for v in box)


def label_for(name: str, score: float, kind: str) -> str:
    if kind == "verified":
        return f"{name} {score:.2f}"
    if kind == "rejected":  # the detector's guess stays visible to the reviewer, marked as wrong
        return f"not {name}"
    return f"{name}? {score:.2f}"


def annotate_case(
    out_dir: Path, frames: list[dict[str, Any]], detections: dict[str, Any], items: list[dict[str, Any]],
    kind_of: dict[tuple[str, str, tuple[float, ...]], str] | None = None,
    best_frames: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Flat-lay stills plus one frame per item: `best_frames[item_id]` if given, else the detector's best.
    `kind_of[box_key(...)]` sets each box's colour (verified, rejected, candidate)."""
    names = {i["item_id"]: i["name"] for i in items}
    by_id = {f["frame_id"]: f for f in frames}
    wanted = [f["frame_id"] for f in frames if f["source"] == "still" and f["step"] == "flatlay"]
    picks = dict(best_frames or {})
    for item_id, summary in detections["items"].items():
        if item_id not in picks and summary["best"]:
            picks[item_id] = summary["best"]["frame_id"]
    for fid in picks.values():
        if fid not in wanted:
            wanted.append(fid)

    ann_dir = out_dir / "annotated"
    if ann_dir.exists():
        for old in ann_dir.glob("*.jpg"):
            old.unlink()
    written: list[dict[str, Any]] = []
    for fid in wanted:
        dets = detections["frames"].get(fid, [])
        kinds = kind_of or {}
        boxes = []
        for d in dets:
            kind = kinds.get(box_key(fid, d["item_id"], d["box"]), "candidate")
            boxes.append((d["box"], label_for(names.get(d["item_id"], d["item_id"]), d["score"], kind), kind))
        dest = ann_dir / f"{fid}.jpg"
        draw(storage.from_data(by_id[fid]["path"]), boxes, dest)
        written.append({"frame_id": fid, "step": by_id[fid]["step"], "path": storage.relative_to_data(dest),
                        "boxes": len(boxes)})
    return written
