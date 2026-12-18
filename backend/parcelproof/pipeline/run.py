"""Runs the pipeline for one case.

analyse_case(): seal → assemble → frames → coverage → binding → detect → verify → decide → annotate. Writes
only derived files (data/derived/cases/{case_id}/), never evidence or the DB, so the golden runner can
re-run it with other thresholds. Frames, detections and verifier answers are cached by their inputs.

run_case(): analyse_case, then report.json, the signed manifest and the case row, once. A case that
already has a signature is never analysed or signed again.
"""

from __future__ import annotations

import hashlib
import logging
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from parcelproof.core import db, keys, storage
from parcelproof.core.config import PIPELINE_VERSION, PipelineConfig
from parcelproof.core.crypto import canonical_json
from parcelproof.core.models import PACKING_STEPS, STEPS
from parcelproof.core.timeutil import iso, utcnow
from parcelproof.pipeline import decide
from parcelproof.pipeline.annotate import annotate_case, box_key
from parcelproof.pipeline.assemble import assemble_session
from parcelproof.pipeline.binding import BindingResult, bind_parcel
from parcelproof.pipeline.context import CaseContext, load_context
from parcelproof.pipeline.coverage import compute_coverage
from parcelproof.pipeline.detect import run_detection
from parcelproof.pipeline.frames import index_frames
from parcelproof.pipeline.ledger import pace_check, seal_session
from parcelproof.pipeline.media import require_ffmpeg
from parcelproof.pipeline.report import build_report
from parcelproof.pipeline.sign import adopt_signed_set, build_manifest, write_signed_set
from parcelproof.pipeline.verify import run_product_check, run_verification
from parcelproof.providers import Detector, Verifier, get_detector, get_verifier

log = logging.getLogger("parcelproof.pipeline")
WORKER = "Worker::analysis"


@dataclass
class Analysis:
    ctx: CaseContext
    integrity: dict[str, Any]
    media: dict[str, Any]
    frames: list[dict[str, Any]]
    coverage: dict[str, Any]
    binding: BindingResult
    detections: dict[str, Any]
    verification: dict[str, Any]
    decisions: dict[str, decide.ItemDecision]
    outcomes: list[decide.ClaimOutcome]
    notes: list[decide.Note]
    strength: decide.Strength
    annotated: list[dict[str, Any]]
    best_frames: dict[str, str]
    timings: dict[str, int] = field(default_factory=dict)
    main_product: dict[str, Any] | None = None


def _best_frames(verification: dict[str, Any]) -> dict[str, str]:
    """Per item, the frame to show: its first confirmed crop, else its first checked crop."""
    out = {}
    for item_id, checks in verification["items"].items():
        yes = [c for c in checks if c["verifier"] == "yes"]
        pick = (yes or checks or [None])[0]
        if pick:
            out[item_id] = pick["frame_id"]
    return out


def analyse_case(
    conn: sqlite3.Connection, case_id: str, detector: Detector | None = None, verifier: Verifier | None = None,
    cfg: PipelineConfig | None = None, out_dir: Path | None = None,
) -> Analysis:
    require_ffmpeg()
    ctx = load_context(conn, case_id, cfg)
    ctx.out_override = out_dir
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
        frames = index_frames(sess, media, cfg.section("frames"))["frames"]

    steps = list(PACKING_STEPS if sess.row["mode"] == "packing" else STEPS)
    with stage("coverage"):
        coverage = compute_coverage(steps, frames, sess.events, cfg.section("coverage"))
    ctx.write_json("coverage.json", coverage)

    with stage("binding"):
        binding = bind_parcel(ctx.case["order_id"], frames, keys.seal_secret())
    ctx.write_json("binding.json", binding.__dict__)

    det = detector or get_detector()
    ver = verifier or get_verifier(det)
    client = getattr(det, "client", None) or getattr(ver, "client", None)
    if client is not None:
        client.require_ready()  # raises ModelHostUnavailable: the job waits instead of failing

    with stage("detect"):
        detections = run_detection(sess, frames, ctx.items, det, cfg.section("detector"), cfg.section("model_host"))
    ctx.write_json("detections.json", detections)

    with stage("verify"):
        verification = run_verification(sess, frames, detections, ctx.items, ver, cfg.section("verifier"))
    with stage("product"):
        product_check = run_product_check(sess, frames, verification, ctx.items, ctx.product, ver,
                                          cfg.section("verifier"))
    verification["main_product"] = product_check
    if product_check:
        verification["calls"] += product_check["calls"]
    ctx.write_json("verification.json", verification)

    with stage("decide"):
        flat = (verification["flatlay"] or {}).get("answers")
        decisions = {}
        for item in ctx.items:
            checks = tuple(decide.CropCheck(c["frame_id"], c["verifier"]) for c in verification["items"][item["item_id"]])
            decisions[item["item_id"]] = decide.decide_item(
                decide.ItemInput(item["item_id"], int(item.get("quantity", 1)), checks,
                                 flat.get(item["item_id"]) if flat else None),
                coverage["full"],
            )
        claim = db.loads(ctx.case["claim_json"])
        lines = [decide.ClaimLine(c["item_id"], c["type"]) for c in claim.get("items", [])]
        main_product = None
        if product_check:
            pd = decide.decide_main_product(product_check["answer"], product_check["reason"],
                                            bool(ctx.product.get("model_number")), product_check["model_in_text"])
            main_product = {"item_id": product_check["item_id"], "status": pd.status, "reason": pd.reason,
                            "verifier": product_check["answer"], "product_seen": product_check["product_seen"],
                            "text_seen": product_check["text_seen"], "frame_id": product_check["frame_id"]}
        outcomes, notes = decide.reconcile(
            bool(claim.get("all_good")), lines, decisions,
            main_product=main_product["status"] if main_product else None,
            main_item_id=main_product["item_id"] if main_product else None,
        )
        strength = decide.evidence_strength(decide.EvidenceFacts(
            full_coverage=coverage["full"],
            binding=binding.status,
            pace_ok=integrity["pace"]["ok"],
            discontinuity=bool(integrity["interruptions"] or integrity["missing_seq"] or integrity["arrival_gaps"]),
            files_ok=integrity["files_ok"] and all(o["matches_chunks"] for o in integrity["originals"]),
        ))

    with stage("annotate"):
        kind_of = {}
        for item_id, checks in verification["items"].items():
            for c in checks:
                kind_of[box_key(c["frame_id"], item_id, c["box"])] = {"yes": "verified", "no": "rejected"}.get(
                    c["verifier"], "candidate")
        best = _best_frames(verification)
        annotated = annotate_case(ctx.out_dir, frames, detections, ctx.items, kind_of, best)

    return Analysis(ctx, integrity, media, frames, coverage, binding, detections, verification, decisions, outcomes,
                    notes, strength, annotated, best, timings, main_product)


def summarize(a: Analysis) -> dict[str, Any]:
    selected = [f for f in a.frames if f["selected"]]
    return {
        "case_id": a.ctx.case_id,
        "session_id": a.ctx.main.session_id,
        "pipeline_version": PIPELINE_VERSION,
        "config_sha256": a.ctx.cfg.sha256,
        "stages_ms": a.timings,
        "integrity": {
            "files_ok": a.integrity["files_ok"],
            "missing_seq": a.integrity["missing_seq"],
            "arrival_gaps": len(a.integrity["arrival_gaps"]),
            "interruptions": len(a.integrity["interruptions"]),
            "pace_ok": a.integrity["pace"]["ok"],
        },
        "frames": {
            "decoded": sum(1 for f in a.frames if f["source"] == "video"),
            "selected_video": sum(1 for f in selected if f["source"] == "video"),
            "stills": sum(1 for f in a.frames if f["source"] == "still"),
        },
        "coverage": {"full": a.coverage["full"], "weak_steps": a.coverage["weak_steps"]},
        "binding": {"status": a.binding.status, "method": a.binding.method},
        "verifier": {"calls": a.verification["calls"], "cached": a.verification["cached"],
                     "flatlay": (a.verification["flatlay"] or {}).get("answers")},
        "items": {i: {"status": d.status, "qty_seen": d.qty_seen, "reason": d.reason} for i, d in a.decisions.items()},
        "main_product": a.main_product,
        "claim_outcomes": [o.__dict__ for o in a.outcomes],
        "evidence_strength": a.strength.level,
        "weaknesses": list(a.strength.weaknesses),
        "annotated": [x["path"] for x in a.annotated],
    }


def run_case(
    conn: sqlite3.Connection, case_id: str, detector: Detector | None = None, verifier: Verifier | None = None,
) -> dict[str, Any]:
    case = db.row(conn, "SELECT * FROM cases WHERE case_id=?", (case_id,))
    if case is None:
        raise ValueError(f"no case {case_id}")
    if case["signature_b64"]:
        log.info("case already signed; nothing to do", extra={"case_id": case_id, "event": "already_signed"})
        return {"case_id": case_id, "already_signed": True, "stages_ms": {}, "coverage": {"full": None}}

    a = analyse_case(conn, case_id, detector, verifier)
    t0 = time.perf_counter()
    key = keys.signing_key()
    fingerprint = keys.fingerprint()
    claim = {**db.loads(case["claim_json"]), "stated_at": case["claim_stated_at"]}
    report = build_report(
        case=case, order_id=case["order_id"], session_ids=[s.session_id for s in a.ctx.sessions], items=a.ctx.items,
        integrity=a.integrity, coverage=a.coverage, binding=a.binding, verification=a.verification,
        decisions=a.decisions, outcomes=a.outcomes, notes=a.notes, strength=a.strength, annotated_for=a.best_frames,
        detector_model=a.detections["model_id"], config_sha256=a.ctx.cfg.sha256, fingerprint=fingerprint, claim=claim,
        main_product=a.main_product,
    )
    report_bytes = canonical_json(report.model_dump(mode="json"))
    folder = storage.case_dir(case_id)
    report_rel = storage.relative_to_data(folder / "report.json")
    manifest = build_manifest(
        case=case,
        sessions=[{"row": s.row, "chunks": s.chunks, "chain_head": a.integrity["chain_head"],
                   "originals": a.integrity["originals"]} for s in a.ctx.sessions[:1]],
        report_bytes=report_bytes, report_rel=report_rel, created_at=report.created_at,
        pipeline_version=PIPELINE_VERSION, config_sha256=a.ctx.cfg.sha256,
        models=report.models.model_dump(), fingerprint=fingerprint,
    )
    try:
        manifest_bytes, signature = write_signed_set(case_id, report_bytes, manifest, key)
    except FileExistsError:
        manifest_bytes, signature, report_bytes = adopt_signed_set(case_id, key.public_key())
        log.warning("adopted a signed set written before a crash", extra={"case_id": case_id, "event": "signed_set_adopted"})
    report_dict = db.loads(report_bytes.decode())
    now = iso(utcnow())
    with db.transaction(conn):
        conn.execute(
            "UPDATE cases SET report_path=?, manifest_path=?, signature_b64=?, evidence_strength=?, outcomes_json=?,"
            " updated_at=? WHERE case_id=? AND signature_b64 IS NULL",
            (report_rel, storage.relative_to_data(folder / "manifest.json"), signature,
             report_dict["evidence_strength"], db.dumps(report_dict["claim_outcomes"]), now, case_id),
        )
        db.audit(conn, WORKER, "report_signed", {
            "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "fingerprint": fingerprint, "evidence_strength": report_dict["evidence_strength"],
            "statuses": {i["item_id"]: i["status"] for i in report_dict["items"]},
        }, case_id=case_id)
    a.timings["report_sign"] = round((time.perf_counter() - t0) * 1000)
    summary = summarize(a)
    a.ctx.write_json("run.json", summary)
    return summary
