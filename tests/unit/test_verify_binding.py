"""Verifier prompts and parsing, crop choice and geometry, and parcel binding (QR seal and label text)."""

import cv2
import numpy as np

from parcelproof.core.crypto import make_seal
from parcelproof.pipeline.binding import decide_binding, find_order_ids
from parcelproof.pipeline.prompts import flatlay_schema, parse_crop, parse_flatlay
from parcelproof.pipeline.verify import crop_rank, encode, pick_crops

ITEMS = [{"item_id": "remote", "name": "remote control", "quantity": 1},
         {"item_id": "cord", "name": "power cord", "quantity": 1}]


def test_parse_crop_answers_and_fallbacks():
    ok = parse_crop('{"object_seen": "phone", "answer": "no", "reason": "a phone"}')
    assert (ok.answer, ok.object_seen, ok.error) == ("no", "phone", None)
    assert parse_crop("not json").answer == "unsure" and parse_crop("not json").error == "invalid_json"
    assert parse_crop('{"answer": "maybe"}').error == "invalid_answer"
    assert parse_crop('["yes"]').answer == "unsure"


def test_parse_flatlay_ignores_extras_and_defaults_to_unsure():
    fa = parse_flatlay('{"objects_seen": ["remote", "cat"], "items": {"remote": "yes", "toaster": "yes"}}', ITEMS)
    assert fa.answers == {"remote": "yes", "cord": "unsure"} and fa.objects_seen == ("remote", "cat")
    assert parse_flatlay("{}", ITEMS).answers == {"remote": "unsure", "cord": "unsure"}


def test_flatlay_schema_requires_every_item():
    schema = flatlay_schema(ITEMS)
    assert schema["properties"]["items"]["required"] == ["remote", "cord"]


def test_crops_are_picked_flatlay_first_then_by_score():
    frames = {
        "still-9": {"source": "still", "step": "flatlay"},
        "s0-1": {"source": "video", "step": "unpack"},
        "s0-2": {"source": "video", "step": "flatlay"},
        "s0-3": {"source": "video", "step": "empty_box"},
    }
    det = lambda s: {"item_id": "remote", "score": s, "box": [0.1, 0.1, 0.2, 0.2], "label": "remote control"}
    per_frame = {"s0-1": [det(0.9)], "s0-3": [det(0.5)], "s0-2": [det(0.4)], "still-9": [det(0.31)]}
    picks = pick_crops(ITEMS[0], per_frame, frames, 3)
    assert [fid for fid, _ in picks] == ["still-9", "s0-2", "s0-3"]
    assert crop_rank(frames["s0-1"], det(0.9)) > crop_rank(frames["s0-3"], det(0.1))


def test_quantity_items_check_every_box_in_the_best_frame():
    frames = {"still-9": {"source": "still", "step": "flatlay"}, "s0-1": {"source": "video", "step": "unpack"}}
    box = lambda x, s: {"item_id": "mug", "score": s, "box": [x, 0.1, x + 0.1, 0.2], "label": "mug"}
    per_frame = {"still-9": [box(0.1, 0.5), box(0.3, 0.4), box(0.5, 0.35)], "s0-1": [box(0.1, 0.9)]}
    picks = pick_crops({"item_id": "mug", "quantity": 3}, per_frame, frames, 1)
    assert sum(1 for fid, _ in picks if fid == "still-9") == 3


def test_encode_scales_small_crops_up_and_big_ones_down():
    tiny = np.zeros((20, 60, 3), np.uint8)
    big = np.zeros((2000, 1000, 3), np.uint8)
    up = cv2.imdecode(np.frombuffer(encode(tiny, 768, 256), np.uint8), cv2.IMREAD_COLOR)
    down = cv2.imdecode(np.frombuffer(encode(big, 768, 256), np.uint8), cv2.IMREAD_COLOR)
    assert max(up.shape[:2]) == 256 and max(down.shape[:2]) == 768


def test_order_ids_survive_common_ocr_misreads():
    assert find_order_ids("Ship to: Asha\nOrder ORD-1003 / Box 1") == {"ORD-1003"}
    assert find_order_ids("0RD 1OO3") == {"ORD-1003"}
    assert find_order_ids("ORD-l0S8") == {"ORD-1058"}
    assert find_order_ids("RECORD 12") == set()


def test_binding_rules():
    assert decide_binding("ORD-1003", ["ORD-1003"], set()).status == "bound"
    other = decide_binding("ORD-1003", ["ORD-1001"], {"ORD-1003"})
    assert (other.status, other.signals) == ("mismatch", ["seal_other_order"])  # the seal outranks the text
    forged = decide_binding("ORD-1003", [None], set())
    assert (forged.status, forged.signals) == ("mismatch", ["seal_invalid"])
    assert decide_binding("ORD-1003", [], {"ORD-1003", "ORD-1004"}).status == "bound"
    assert decide_binding("ORD-1003", [], {"ORD-1004"}).status == "mismatch"
    assert decide_binding("ORD-1003", [], set()).status == "unverified"


def test_a_real_qr_seal_round_trips_through_opencv():
    text = make_seal(b"k" * 32, "ORD-1003", "abc123")
    qr = cv2.QRCodeEncoder.create().encode(text)
    img = cv2.resize(qr, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    img = cv2.copyMakeBorder(img, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)
    decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR))
    assert decoded == text
