import cv2
import numpy as np

from parcelproof.pipeline.coverage import compute_coverage
from parcelproof.pipeline.frames import hamming, phash, score_image, select_frames, step_at, step_timeline

CFG = {"blur_min": 60, "brightness_min": 50, "phash_dedupe": 6, "max_per_step": 3, "max_total": 6}
COV = {"label_min_frames": 2, "flatlay_min_stills": 1, "flatlay_min_frames": 2, "emptybox_min_frames": 1}
STEPS = ["label", "sealed", "open", "unpack", "flatlay", "empty_box"]


def _pattern(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (rng.random((240, 320)) * 255).astype(np.uint8)


def test_phash_same_image_is_identical_and_different_images_differ():
    a = _pattern(1)
    assert hamming(phash(a), phash(a.copy())) == 0
    assert hamming(phash(a), phash(cv2.GaussianBlur(a, (3, 3), 0))) <= 10  # near-duplicate
    assert hamming(phash(a), phash(_pattern(2))) > 15


def test_scores_see_blur_and_darkness():
    sharp = score_image(cv2.cvtColor(_pattern(3), cv2.COLOR_GRAY2BGR))
    blurred = score_image(cv2.cvtColor(cv2.GaussianBlur(_pattern(3), (21, 21), 8), cv2.COLOR_GRAY2BGR))
    dark = score_image(np.full((240, 320, 3), 12, np.uint8))
    assert sharp["sharpness"] > 60 > blurred["sharpness"]
    assert dark["brightness"] < 50


def test_step_timeline_tags_frames_per_segment():
    events = [
        {"type": "step", "step": "label", "offset_ms": 0, "segment": 0},
        {"type": "step", "step": "sealed", "offset_ms": 4000, "segment": 0},
        {"type": "interrupted", "step": None, "offset_ms": 6000, "segment": 0},
        {"type": "step", "step": "sealed", "offset_ms": 0, "segment": 1},
        {"type": "step", "step": "open", "offset_ms": 2500, "segment": 1},
    ]
    tl = step_timeline(events)
    assert step_at(tl, 0, 0) == "label" and step_at(tl, 0, 3999) == "label" and step_at(tl, 0, 4000) == "sealed"
    assert step_at(tl, 1, 1000) == "sealed" and step_at(tl, 1, 9000) == "open"
    assert step_at(tl, 2, 0) is None


def _frame(i, step, sharp=200.0, bright=120.0, ph=None):
    return {"frame_id": f"f{i}", "segment": 0, "t_ms": i * 500, "step": step, "sharpness": sharp,
            "brightness": bright, "phash": ph if ph is not None else (1 << i) * 0x0F0F_0F0F, "source": "video"}


def test_selection_drops_bad_frames_dedupes_and_caps():
    frames = [
        _frame(0, None),
        _frame(1, "label", bright=20),
        _frame(2, "label", sharp=10),
        _frame(3, "label", ph=0),
        _frame(4, "label", ph=1),  # 1 bit from frame 3: duplicate
        *[_frame(i, "flatlay", ph=(0xFFFF << (i * 4)) & (2**64 - 1)) for i in range(5, 11)],
        *[_frame(i, "unpack", ph=(0xFF00FF << (i * 2)) & (2**64 - 1)) for i in range(11, 15)],
    ]
    select_frames(frames, CFG)
    reason = {f["frame_id"]: f["reason"] for f in frames}
    assert reason["f0"] == "no_step" and reason["f1"] == "dark" and reason["f2"] == "blurry"
    assert reason["f4"] == "duplicate"
    selected = [f for f in frames if f["selected"]]
    assert len(selected) <= CFG["max_total"]
    by_step = {s: sum(1 for f in selected if f["step"] == s) for s in ("label", "flatlay", "unpack")}
    assert by_step["flatlay"] == 3  # per-step cap, and flat-lay comes first
    assert by_step["label"] >= 1 and by_step["unpack"] >= 1  # every step keeps something
    assert {f["reason"] for f in frames if f["step"] == "flatlay" and not f["selected"]} == {"step_cap"}


def _cov_frame(step, source="video", reason=None):
    return {"step": step, "source": source, "reason": reason, "selected": reason is None}


def test_coverage_rules():
    events = [{"type": "step", "step": s} for s in ("label", "sealed", "unpack", "flatlay", "empty_box")]
    events.append({"type": "skip", "step": "sealed"})
    frames = [
        _cov_frame("label"), _cov_frame("label", "still"),
        _cov_frame("sealed"),
        _cov_frame("unpack", reason="blurry"),
        _cov_frame("flatlay", "still"),
        _cov_frame("empty_box", reason="dark"), _cov_frame("empty_box", reason="dark"),
    ]
    cov = compute_coverage(STEPS, frames, events, COV)
    by = {s["step"]: s for s in cov["steps"]}
    assert by["label"]["passed"]  # one sharp frame + one still = 2
    assert by["sealed"]["reason"] == "skipped"
    assert by["open"]["reason"] == "not_recorded"
    assert by["unpack"]["reason"] == "too_few_sharp_frames"
    assert by["flatlay"]["passed"]  # a still alone is enough
    assert by["empty_box"]["reason"] == "too_dark"
    assert cov["full"] is False and set(cov["weak_steps"]) == {"sealed", "open", "unpack", "empty_box"}

    frames.append(_cov_frame("empty_box"))
    assert compute_coverage(STEPS, frames, events, COV)["full"] is True
