"""Builds report.json from the pipeline's outputs and decide.py's results, with every rule code explained in
plain words. Wording rules: supported, contradicted, inconclusive; never an accusation."""

from __future__ import annotations

from typing import Any

from parcelproof.core.config import PIPELINE_VERSION
from parcelproof.core.models import (
    BindingOut,
    ClaimOutcomeOut,
    CoverageResult,
    EvidenceCheck,
    EvidenceQuality,
    IntegritySummary,
    ItemResult,
    MainProductOut,
    Report,
    ReportModels,
    ReportNote,
    RiskSignal,
    StepResult,
    StoredClaim,
)
from parcelproof.core.timeutil import iso, utcnow
from parcelproof.pipeline.binding import BindingResult
from parcelproof.pipeline.decide import ClaimOutcome, ItemDecision, Note, Strength

ITEM_TEXT = {
    "confirmed": "Seen and confirmed by both checks.",
    "fewer_than_expected": "Seen, but fewer than the order lists.",
    "fewer_than_expected_coverage_gap": "Seen fewer times than the order lists, and a step is missing, so the count can't be confirmed.",
    "coverage_gap": "The flat-lay or empty-box step is missing or unclear, so we can't tell.",
    "verifier_unsure": "Something like it appeared, but the check couldn't confirm it.",
    "rejected_boxes_not_in_flatlay": "Not seen: the possible matches were other objects, and it isn't in the flat-lay.",
    "not_in_flatlay": "Not seen anywhere in the recording, and not in the flat-lay.",
    "flatlay_only": "The flat-lay overview suggests it's there, but no clear view confirmed it.",
    "flatlay_disagrees": "A close-up matched it, but it isn't in the flat-lay (it may be a picture on the packaging).",
    "flatlay_unsure": "Not seen clearly enough to decide.",
    "no_flatlay_check": "There was no flat-lay photo to check.",
}

OUTCOME_TEXT = {
    "not_seen": "The footage agrees: it was not seen in the parcel.",
    "fewer_than_expected": "The footage agrees: fewer were seen than the order lists.",
    "seen": "The footage shows this item in the parcel.",
    "inconclusive": "The footage can't confirm this either way.",
    "unknown_item": "This item isn't on the order.",
    "product_mismatch": "The footage agrees: the product differs from the listing.",
    "product_match": "The footage shows the listed product.",
    "product_not_checked": "Wrong-product claims are checked by the reviewer from the footage.",
    "product_inconclusive": "The product check couldn't tell from the footage; the reviewer will look.",
    "damage_not_checked": "Damage is checked by the reviewer from the footage.",
}

PRODUCT_TEXT = {
    "same_product": "The product looks like the one listed.",
    "same_product_model_read": "The product looks like the one listed, and its model number was read.",
    "different_product": "The product looks different from the listing, and the listed model number wasn't found on it.",
    "product_model_number_matches": "The checker doubted the product, but the listed model number was read on it.",
    "product_no_reason": "The checker doubted the product but gave no reason.",
    "product_no_model_number": "The listing has no model number to compare with.",
    "product_unsure": "The product couldn't be checked clearly in the footage.",
    "product_not_checked": "There was no clear view of the product to check.",
}

WEAKNESS_TEXT = {
    "files_changed": ("Some recording files changed after upload.", None),
    "parcel_mismatch": ("The label or seal belongs to a different order.", None),
    "parcel_not_bound": ("The shipping label couldn't be read.",
                         "Next time, hold the shipping label steady and close enough to read."),
    "coverage_gap": ("The flat-lay or empty-box step is missing or unclear.",
                     "Next time, lay every item flat and show the empty box, holding the phone still."),
    "pace_failed": ("The recording didn't arrive at live speed.", None),
    "discontinuity": ("The recording was interrupted or had gaps.",
                      "Next time, keep the app open until you tap Finish."),
}

NOTE_TEXT = {
    "not_observed_but_all_good": "We didn't see the {name}. If it's missing, you can still report it.",
    "partial_but_all_good": "We saw fewer {name} than the order lists. If some are missing, you can still report it.",
}


def build_report(
    *, case: dict[str, Any], order_id: str, session_ids: list[str], items: list[dict[str, Any]],
    integrity: dict[str, Any], coverage: dict[str, Any], binding: BindingResult, verification: dict[str, Any],
    decisions: dict[str, ItemDecision], outcomes: list[ClaimOutcome], notes: list[Note], strength: Strength,
    annotated_for: dict[str, str], detector_model: str, config_sha256: str, fingerprint: str,
    claim: dict[str, Any], main_product: dict[str, Any] | None = None,
) -> Report:
    names = {i["item_id"]: i["name"] for i in items}
    flat = (verification.get("flatlay") or {}).get("answers", {})
    item_results = []
    for item in items:
        d = decisions[item["item_id"]]
        evidence = [EvidenceCheck(**{k: c[k] for k in ("frame_id", "step", "t", "box", "det_score", "verifier",
                                                        "object_seen", "reason")})
                    for c in verification["items"].get(item["item_id"], [])]
        item_results.append(ItemResult(
            item_id=item["item_id"], name=item["name"], expected_qty=int(item.get("quantity", 1)), status=d.status,
            qty_seen=d.qty_seen, reason=d.reason, explanation=ITEM_TEXT.get(d.reason, d.reason),
            critical=bool(item.get("critical")), evidence=evidence, flatlay_verifier=flat.get(item["item_id"]),
            annotated=annotated_for.get(item["item_id"]),
        ))

    reasons = [WEAKNESS_TEXT[w][0] for w in strength.weaknesses]
    tip = next((WEAKNESS_TEXT[w][1] for w in strength.weaknesses if WEAKNESS_TEXT[w][1]), None)
    quality = EvidenceQuality(level="good" if strength.level == "strong" else "limited", reasons=reasons, tip=tip)

    risks = [RiskSignal(code=s, detail=binding.detail) for s in binding.signals]
    if not integrity["files_ok"]:
        risks.append(RiskSignal(code="files_changed", detail=f"{len(integrity['file_problems'])} stored chunk(s) no longer match the ledger"))
    if integrity["missing_seq"]:
        risks.append(RiskSignal(code="missing_chunks", detail=f"chunks never received: {integrity['missing_seq'][:20]}"))
    if not integrity["pace"]["ok"]:
        risks.append(RiskSignal(code="faster_than_live", detail=f"{integrity['pace']['media_s']:.0f} s of video arrived in {integrity['pace']['wall_s']:.0f} s"))
    if integrity["interruptions"]:
        risks.append(RiskSignal(code="interrupted", detail=f"recording interrupted {len(integrity['interruptions'])} time(s)"))
    if integrity["arrival_gaps"]:
        longest = max(g["seconds"] for g in integrity["arrival_gaps"])
        risks.append(RiskSignal(code="upload_gap", detail=f"{len(integrity['arrival_gaps'])} gap(s) between chunks, longest {longest:.0f} s"))
    for o in outcomes:
        if o.outcome == "contradicted":
            risks.append(RiskSignal(code="claim_contradicted", detail=f"{names.get(o.item_id, o.item_id)}: {OUTCOME_TEXT[o.reason]}"))

    return Report(
        case_id=case["case_id"], order_id=order_id, session_ids=session_ids, created_at=iso(utcnow()),
        pipeline_version=PIPELINE_VERSION, config_sha256=config_sha256,
        evidence_strength=strength.level, weaknesses=list(strength.weaknesses), quality=quality,
        coverage=CoverageResult(full=coverage["full"], steps=[StepResult(**{k: s[k] for k in (
            "step", "recorded", "skipped", "passed", "reason", "usable_frames", "stills")}) for s in coverage["steps"]]),
        binding=BindingOut(status=binding.status, method=binding.method, detail=binding.detail),
        integrity=IntegritySummary(
            chunks=integrity["chunks"], missing_seq=integrity["missing_seq"], checksums_ok=integrity["files_ok"],
            realtime_ok=integrity["pace"]["ok"], wall_s=integrity["pace"]["wall_s"], media_s=integrity["pace"]["media_s"],
            discontinuities=len(integrity["interruptions"]) + len(integrity["arrival_gaps"]),
            chain_heads={integrity["session_id"]: integrity["chain_head"]},
        ),
        items=item_results,
        claim=StoredClaim(**claim),
        claim_outcomes=[ClaimOutcomeOut(item_id=o.item_id, type=o.type, outcome=o.outcome, reason=o.reason,
                                        explanation=OUTCOME_TEXT.get(o.reason, o.reason)) for o in outcomes],
        notes=[ReportNote(item_id=n.item_id, code=n.code, text=NOTE_TEXT[n.code].format(name=names.get(n.item_id, n.item_id)))
               for n in notes],
        risk_signals=risks,
        main_product=MainProductOut(**main_product, explanation=PRODUCT_TEXT.get(main_product["reason"], main_product["reason"]))
        if main_product else None,
        models=ReportModels(detector=detector_model, verifier=verification["model_id"],
                            prompt_version=verification["prompt_version"]),
        signing_key_fingerprint=fingerprint,
    )
