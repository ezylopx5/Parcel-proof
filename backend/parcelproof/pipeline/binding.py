"""Parcel binding: does the recording show this order's parcel?

1. QR seal (strongest): a `PP1|order|nonce|mac` code anywhere in the label frames, checked with the seal
   HMAC. Other QR codes (most product boxes carry one) are ignored.
2. Label text: Tesseract on the sharpest label frames and stills, looking for the order ID after undoing
   common OCR confusions (O/0, I/1, S/5, B/8).

Result: `bound` (this order), `mismatch` (a different order's seal or ID), or `unverified` (nothing
readable). A seal that fails its HMAC is a mismatch with a risk signal.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any

import cv2

from parcelproof.core import storage
from parcelproof.core.crypto import verify_seal

MAX_OCR_IMAGES = 6
_ORDER_RE = re.compile(r"[O0Q]R[D0O]([0-9OQILSBZ]{4})")
_DIGIT_FIX = str.maketrans({"O": "0", "Q": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2"})


@dataclass
class BindingResult:
    status: str  # bound | mismatch | unverified
    method: str  # qr | label_text | none
    detail: str = ""
    seen_ids: list[str] = field(default_factory=list)
    signals: list[str] = field(default_factory=list)


def find_order_ids(text: str) -> set[str]:
    """Order IDs (ORD-1234) in OCR text, tolerant of spacing, punctuation and the usual misreads."""
    flat = re.sub(r"[^A-Z0-9]", "", text.upper())
    return {f"ORD-{m.group(1).translate(_DIGIT_FIX)}" for m in _ORDER_RE.finditer(flat)}


def decide_binding(order_id: str, seals: list[str | None], ocr_ids: set[str]) -> BindingResult:
    """`seals`: for each ParcelProof seal decoded, the order ID it authenticates, or None if its HMAC failed."""
    if seals:
        good = [s for s in seals if s]
        if order_id in good:
            return BindingResult("bound", "qr", "QR seal matches this order", sorted(set(good)))
        if good:
            return BindingResult("mismatch", "qr", "QR seal belongs to a different order", sorted(set(good)),
                                 ["seal_other_order"])
        return BindingResult("mismatch", "qr", "QR seal failed its check", [], ["seal_invalid"])
    if order_id in ocr_ids:
        return BindingResult("bound", "label_text", "order ID read from the label", sorted(ocr_ids))
    if ocr_ids:
        return BindingResult("mismatch", "label_text", "label shows a different order ID", sorted(ocr_ids),
                             ["label_other_order"])
    return BindingResult("unverified", "none", "no seal or readable order ID in the label step")


def _label_images(frames: list[dict[str, Any]]) -> list[dict[str, Any]]:
    label = [f for f in frames if f["step"] == "label" and (f["selected"] or f["source"] == "still")]
    stills = sorted((f for f in label if f["source"] == "still"), key=lambda f: -f["sharpness"])
    video = sorted((f for f in label if f["source"] == "video"), key=lambda f: -f["sharpness"])
    return (stills + video)[:MAX_OCR_IMAGES]


def read_text(img: Any) -> str:
    """Tesseract on one BGR image (sparse text mode); empty if Tesseract is missing or times out."""
    exe = shutil.which("tesseract")
    if exe is None:
        return ""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if max(gray.shape) < 1600:
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    ok, buf = cv2.imencode(".png", gray)
    if not ok:
        return ""
    try:
        out = subprocess.run([exe, "stdin", "stdout", "--psm", "11"], input=buf.tobytes(), capture_output=True,
                             timeout=30, check=False)
    except subprocess.TimeoutExpired:
        return ""
    return out.stdout.decode(errors="replace")


def bind_parcel(order_id: str, frames: list[dict[str, Any]], seal_secret: bytes) -> BindingResult:
    detector = cv2.QRCodeDetector()
    seals: list[str | None] = []
    ocr_ids: set[str] = set()
    for f in _label_images(frames):
        img = cv2.imread(str(storage.from_data(f["path"])))
        if img is None:
            continue
        text, _, _ = detector.detectAndDecode(img)
        if text and text.startswith("PP1|"):
            seals.append(verify_seal(seal_secret, text))
            continue
        if not seals:
            ocr_ids |= find_order_ids(read_text(img))
    return decide_binding(order_id, seals, ocr_ids)
