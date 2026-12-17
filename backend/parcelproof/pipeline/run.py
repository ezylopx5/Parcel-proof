"""Runs the pipeline stages for one case and writes their outputs to data/derived/cases/{case_id}/.

M2 stages: seal → assemble → frames → coverage → detect → annotate. Verify, decide, report and sign
(M3) come after detect. Every stage is safe to re-run: originals are write-once and reused, frames and
detections are cached by their inputs. The local stages run before the model host is needed, so a host
outage costs only the detect stage on retry.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from contextlib import contextmanager
from typing import Any

from parcelproof.core.config import PIPELINE_VERSION
from parcelproof.core.models import PACKING_STEPS, STEPS
from parcelproof.pipeline.annotate import annotate_case
from parcelproof.pipeline.assemble import assemble_session
from parcelproof.pipeline.context import load_context
from parcelproof.pipeline.coverage import compute_coverage
from parcelproof.pipeline.detect import run_detection
from parcelproof.pipeline.frames import index_frames
from parcelproof.pipeline.ledger import pace_check, seal_session
from parcelproof.pipeline.media import require_ffmpeg
from parcelproof.providers import Detector, get_detector

log = logging.getLogger("parcelproof.pipeline")


def run_case(conn: sqlite3.Connection, case_id: str, detector: Detector | None = None) -> dict[str, Any]:
    require_ffmpeg()
    ctx = load_context(conn, case_id)
    cfg = ctx.cfg
    sess = ctx.main
    timings: dict[str, int] = {}
    extra = {"case_id": case_id, "session_id": sess.session_id}

    @contextmanager
    def stage(name: str):
        t0 = time.perf_counter()
        yield
        timings[name] = round((time.perf_counter() - t0) * 1000)
        log.info("stage %s done", name, extra={**extra, "event": f"stage_{name}", "duration_ms": timings[name]})

    with stage("seal"):
        integrity = seal_session(sess, cfg.section("integrity"))
    with stage("assemble"):
        media = assemble_session(sess)
    integrity["pace"] = pace_check(
        integrity["wall_s"], media["media_s"], float(cfg.section("integrity").get("pace_tolerance_s", 5))
    )
    integrity["originals"] = [
        {k: s[k] for k in ("segment", "path", "sha256_b64", "matches_chunks", "duration_s", "codec", "width", "height")}
        for s in media["segments"]
    ]
    integrity["playback"] = media["playback"]
    ctx.write_json("integrity.json", integrity)

    with stage("frames"):
        indexed = index_frames(sess, media, cfg.section("frames"))
    frames = indexed["frames"]

    steps = list(PACKING_STEPS if sess.row["mode"] == "packing" else STEPS)
    with stage("coverage"):
        coverage = compute_coverage(steps, frames, sess.events, cfg.section("coverage"))
    ctx.write_json("coverage.json", coverage)

    with stage("detect"):
        det = detector or get_detector()
        client = getattr(det, "client", None)
        if client is not None:
            client.require_ready()  # raises ModelHostUnavailable: the job waits instead of failing
        detections = run_detection(sess, frames, ctx.items, det, cfg.section("detector"), cfg.section("model_host"))
    ctx.write_json("detections.json", detections)

    with stage("annotate"):
        annotated = annotate_case(ctx.out_dir, frames, detections, ctx.items)

    selected = [f for f in frames if f["selected"]]
    summary = {
        "case_id": case_id,
        "session_id": sess.session_id,
        "pipeline_version": PIPELINE_VERSION,
        "config_sha256": cfg.sha256,
        "stages_ms": timings,
        "integrity": {
            "files_ok": integrity["files_ok"],
            "missing_seq": integrity["missing_seq"],
            "arrival_gaps": len(integrity["arrival_gaps"]),
            "interruptions": len(integrity["interruptions"]),
            "pace_ok": integrity["pace"]["ok"],
        },
        "frames": {
            "decoded": sum(1 for f in frames if f["source"] == "video"),
            "selected_video": sum(1 for f in selected if f["source"] == "video"),
            "stills": sum(1 for f in frames if f["source"] == "still"),
        },
        "coverage": {"full": coverage["full"], "weak_steps": coverage["weak_steps"]},
        "detections": {
            item_id: {"frames": len(s["frames_with_box"]), "best_score": s["best"]["score"] if s["best"] else None}
            for item_id, s in detections["items"].items()
        },
        "annotated": [a["path"] for a in annotated],
    }
    ctx.write_json("run.json", summary)
    return summary
