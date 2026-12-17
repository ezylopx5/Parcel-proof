"""Step 4, coverage: was each guided step recorded, and with enough usable frames?

"Full coverage" means the flat-lay and empty-box steps both passed. Without it no item can be called
"not observed" (only inconclusive), because the item could simply not have been shown.
"""

from __future__ import annotations

from typing import Any

from parcelproof.pipeline.frames import skipped_steps


def compute_coverage(
    steps: list[str], frames: list[dict[str, Any]], events: list[dict[str, Any]], cfg: dict[str, Any]
) -> dict[str, Any]:
    started = {e["step"] for e in events if e["type"] == "step" and e["step"]}
    skipped = skipped_steps(events)
    need = {
        "label": int(cfg.get("label_min_frames", 2)),
        "empty_box": int(cfg.get("emptybox_min_frames", 1)),
        "flatlay": int(cfg.get("flatlay_min_frames", 2)),
    }
    flatlay_min_stills = int(cfg.get("flatlay_min_stills", 1))

    out: list[dict[str, Any]] = []
    for step in steps:
        video = [f for f in frames if f["step"] == step and f["source"] == "video"]
        stills = [f for f in frames if f["step"] == step and f["source"] == "still"]
        usable = [f for f in video if f["reason"] not in ("dark", "blurry", "no_step")]
        dark = sum(1 for f in video if f["reason"] == "dark")
        entry: dict[str, Any] = {
            "step": step,
            "recorded": step in started,
            "skipped": step in skipped,
            "frames": len(video),
            "usable_frames": len(usable),
            "selected_frames": sum(1 for f in video if f["selected"]),
            "stills": len(stills),
        }
        if step in skipped:
            passed, reason = False, "skipped"
        elif step not in started:
            passed, reason = False, "not_recorded"
        elif step == "flatlay":
            passed = len(stills) >= flatlay_min_stills or len(usable) >= need["flatlay"]
            reason = None
        else:
            passed = len(usable) + len(stills) >= need.get(step, 1)
            reason = None
        if not passed and reason is None:
            reason = "too_dark" if video and dark * 2 >= len(video) else "too_few_sharp_frames"
        entry["passed"], entry["reason"] = passed, reason
        out.append(entry)

    by_step = {e["step"]: e for e in out}
    full = all(by_step.get(s, {}).get("passed", False) for s in ("flatlay", "empty_box"))
    return {
        "steps": out,
        "full": full,
        "weak_steps": [e["step"] for e in out if not e["passed"]],
    }
