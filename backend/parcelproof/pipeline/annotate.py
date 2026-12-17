"""Annotated stills: boxes and item names drawn on copies of the flat-lay stills and each item's best frame.
Until the verifier runs (M3), every box is a candidate and drawn in amber; verified boxes become green."""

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


def annotate_case(
    out_dir: Path, frames: list[dict[str, Any]], detections: dict[str, Any], items: list[dict[str, Any]],
    kind_of: dict[tuple[str, str], str] | None = None,
) -> list[dict[str, Any]]:
    """Flat-lay stills plus each item's best frame. `kind_of[(frame_id, item_id)]` overrides the colour."""
    names = {i["item_id"]: i["name"] for i in items}
    by_id = {f["frame_id"]: f for f in frames}
    wanted = [f["frame_id"] for f in frames if f["source"] == "still" and f["step"] == "flatlay"]
    for summary in detections["items"].values():
        if summary["best"] and summary["best"]["frame_id"] not in wanted:
            wanted.append(summary["best"]["frame_id"])

    ann_dir = out_dir / "annotated"
    if ann_dir.exists():
        for old in ann_dir.glob("*.jpg"):
            old.unlink()
    written: list[dict[str, Any]] = []
    for fid in wanted:
        dets = detections["frames"].get(fid, [])
        kinds = kind_of or {}
        boxes = [(d["box"], f"{names.get(d['item_id'], d['item_id'])} {d['score']:.2f}",
                  kinds.get((fid, d["item_id"]), "candidate")) for d in dets]
        dest = ann_dir / f"{fid}.jpg"
        draw(storage.from_data(by_id[fid]["path"]), boxes, dest)
        written.append({"frame_id": fid, "step": by_id[fid]["step"], "path": storage.relative_to_data(dest),
                        "boxes": len(boxes)})
    return written
