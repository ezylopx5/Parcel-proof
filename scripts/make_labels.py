"""Printable mock shipping labels for the demo and golden-set orders: the order ID in large type (read by
OCR) and a QR seal signed with the seal secret (checked by the worker). Two labels per A4 page.

python scripts/make_labels.py   ->  data/labels/labels.pdf and page-N.png (git-ignored; the seals are per order)

Print at 100% scale, cut, and tape one to each parcel before recording. Without a printer, the order ID
written large in capitals on paper still lets OCR bind the parcel, just less reliably than the QR seal.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from parcelproof.core import db, keys
from parcelproof.core.config import settings
from parcelproof.core.crypto import make_seal

PAGE = (1240, 1754)  # A4 at 150 dpi
LABEL_H = PAGE[1] // 2


def label(draw: ImageDraw.ImageDraw, page: Image.Image, top: int, order: dict) -> None:
    font = lambda size: ImageFont.load_default(size=size)
    draw.rectangle((40, top + 40, PAGE[0] - 40, top + LABEL_H - 40), outline=0, width=6)
    draw.text((80, top + 70), "PARCELPROOF DEMO LABEL - NOT A REAL SHIPMENT", font=font(30), fill=0)
    draw.text((80, top + 130), order["order_id"], font=font(150), fill=0)
    draw.text((80, top + 320), f"Ship to: {order['display_name']}", font=font(40), fill=0)
    draw.text((80, top + 380), order["title"], font=font(36), fill=0)
    draw.text((80, top + 700), "Seal: scan is checked by ParcelProof", font=font(26), fill=0)
    qr = cv2.QRCodeEncoder.create().encode(make_seal(keys.seal_secret(), order["order_id"], order["seal_nonce"]))
    qr_img = Image.fromarray(qr).resize((380, 380), Image.NEAREST)
    page.paste(qr_img, (PAGE[0] - 80 - 380, top + 380))


def main() -> int:
    with db.session_scope() as conn:
        orders = db.rows(conn, "SELECT o.order_id, o.seal_nonce, u.display_name, p.title FROM orders o"
                               " JOIN users u ON u.user_id=o.customer_id JOIN products p ON p.product_id=o.product_id"
                               " ORDER BY o.order_id")
    pages = []
    for i in range(0, len(orders), 2):
        page = Image.new("L", PAGE, 255)
        draw = ImageDraw.Draw(page)
        for j, order in enumerate(orders[i : i + 2]):
            label(draw, page, j * LABEL_H, order)
        pages.append(page)
    out = settings().data_dir / "labels" / "labels.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(out, save_all=True, append_images=pages[1:], resolution=150)
    for n, page in enumerate(pages, 1):
        page.save(out.parent / f"page-{n}.png")
    print(f"{len(orders)} labels on {len(pages)} pages: {out} (and page-N.png)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
