from parcelproof.pipeline.detect import build_prompt, iou, match_item, nms, postprocess
from parcelproof.providers.base import RawDetection

ITEMS = [
    {"item_id": "heater", "name": "room heater", "phrases": ["room heater", "space heater"], "size_class": "large"},
    {"item_id": "remote", "name": "remote control", "phrases": ["Remote Control"], "size_class": "small"},
    {"item_id": "cord", "name": "power cord", "phrases": ["power cord", "power cable"], "size_class": "small"},
    {"item_id": "manual", "name": "instruction manual", "phrases": ["instruction manual", "booklet"],
     "size_class": "medium"},
]
CFG = {"box_threshold": 0.3, "nms_iou": 0.5, "max_box_area_frac": 0.6}


def test_prompt_is_lowercase_dot_separated_and_maps_every_phrase():
    prompt, phrases = build_prompt(ITEMS)
    assert prompt == "room heater . space heater . remote control . power cord . power cable . instruction manual . booklet ."
    assert phrases["space heater"] == "heater" and phrases["booklet"] == "manual"


def test_match_item_exact_partial_ambiguous_and_none():
    _, phrases = build_prompt(ITEMS)
    assert match_item("remote control", phrases) == "remote"
    assert match_item("Remote", phrases) == "remote"  # GDINO often returns part of the phrase
    assert match_item("heater", phrases) == "heater"
    assert match_item("power", phrases) == "cord"  # half of "power cord" and "power cable": one item
    _, two = build_prompt([*ITEMS, {"item_id": "bank", "name": "power bank", "phrases": ["power bank"]}])
    assert match_item("power", two) is None  # now half of two items' phrases: ambiguous
    assert match_item("cat", phrases) is None


def test_nms_keeps_the_best_of_overlapping_boxes():
    a = {"box": [0.1, 0.1, 0.5, 0.5], "score": 0.9}
    b = {"box": [0.12, 0.1, 0.52, 0.5], "score": 0.6}
    c = {"box": [0.6, 0.6, 0.9, 0.9], "score": 0.5}
    assert iou(a["box"], a["box"]) == 1.0
    assert nms([b, c, a], 0.5) == [a, c]


def test_postprocess_normalizes_filters_and_merges():
    _, phrases = build_prompt(ITEMS)
    by_id = {i["item_id"]: i for i in ITEMS}
    raw = [
        RawDetection("remote control", 0.8, (100, 100, 200, 200)),
        RawDetection("remote", 0.5, (105, 100, 205, 200)),  # same remote, lower score: merged
        RawDetection("remote control", 0.25, (300, 300, 350, 350)),  # below threshold
        RawDetection("power cord", 0.7, (0, 0, 990, 990)),  # small item covering the frame: dropped
        RawDetection("room heater", 0.7, (0, 0, 990, 990)),  # large item may fill the frame
        RawDetection("a cat", 0.9, (10, 10, 50, 50)),  # not on the order
    ]
    dets, dropped = postprocess(raw, 1000, 1000, phrases, by_id, CFG)
    assert [(d["item_id"], d["score"]) for d in dets] == [("heater", 0.7), ("remote", 0.8)]
    assert dets[1]["box"] == [0.1, 0.1, 0.2, 0.2]
    assert dropped == {"below_threshold": 1, "no_item": 1, "too_large": 1}
