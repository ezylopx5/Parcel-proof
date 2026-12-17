"""Mock shipping labels: the order ID in large type (for OCR) and a QR seal signed with the seal secret
(`PP1|order|nonce|mac`, checked by the worker). Used by the PrintSeal route and scripts/make_labels.py."""

from __future__ import annotations

import io

import cv2
from PIL import Image, ImageDraw, ImageFont

from parcelproof.core import keys
from parcelproof.core.crypto import make_seal

LABEL = (1240, 877)  # half an A4 page at 150 dpi


def draw_label(page: Image.Image, top: int, order: dict) -> None:
    """Draws one label at `top` on a greyscale page. `order` needs order_id, seal_nonce, display_name, title."""
    draw = ImageDraw.Draw(page)
    font = lambda size: ImageFont.load_default(size=size)
    w, h = LABEL
    draw.rectangle((40, top + 40, w - 40, top + h - 40), outline=0, width=6)
    draw.text((80, top + 70), "PARCELPROOF DEMO LABEL - NOT A REAL SHIPMENT", font=font(30), fill=0)
    draw.text((80, top + 130), order["order_id"], font=font(150), fill=0)
    draw.text((80, top + 320), f"Ship to: {order['display_name']}", font=font(40), fill=0)
    draw.text((80, top + 380), order["title"], font=font(36), fill=0)
    draw.text((80, top + 700), "Seal: scan is checked by ParcelProof", font=font(26), fill=0)
    qr = cv2.QRCodeEncoder.create().encode(make_seal(keys.seal_secret(), order["order_id"], order["seal_nonce"]))
    page.paste(Image.fromarray(qr).resize((380, 380), Image.NEAREST), (w - 80 - 380, top + 380))


def label_png(order: dict) -> bytes:
    page = Image.new("L", LABEL, 255)
    draw_label(page, 0, order)
    buf = io.BytesIO()
    page.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
