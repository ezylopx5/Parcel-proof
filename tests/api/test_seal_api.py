"""P1: printable QR seal labels for the seller's reviewer (Cedar PrintSeal) and the seller's order list."""

import cv2
import numpy as np
from test_capture_api import _login, client  # noqa: F401  (module-scoped app fixture)

from parcelproof.core import keys
from parcelproof.core.crypto import verify_seal


def test_reviewer_prints_a_seal_that_the_worker_accepts(client):  # noqa: F811
    meera = _login(client, "meera@demo.parcelproof")
    orders = client.get("/api/review/orders", headers=meera).json()
    assert {o["order_id"] for o in orders} >= {"ORD-1001", "ORD-1004"} and orders[0]["customer_name"]
    r = client.get("/api/orders/ORD-1003/seal", headers=meera)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_GRAYSCALE)
    text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    assert verify_seal(keys.seal_secret(), text) == "ORD-1003"


def test_customers_cannot_print_seals(client):  # noqa: F811
    asha = _login(client, "asha@demo.parcelproof")
    assert client.get("/api/orders/ORD-1003/seal", headers=asha).status_code == 403
    assert client.get("/api/review/orders", headers=asha).status_code == 403
