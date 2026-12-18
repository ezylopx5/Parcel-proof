"""Item statuses, claim outcomes and evidence strength. The only place a status is decided.

Pure functions: no I/O, no network, no model calls, no config reads. Inputs are plain dataclasses built from
the pipeline's outputs; every branch returns a reason code that the report, the UI and the agent explain
in plain words. Rules (AGENTS.md section 6):

  observed      a detector box the verifier confirmed `yes`, and the flat-lay check doesn't say `no`;
                quantity seen = most confirmed boxes in one frame
  partial       observed, but fewer than expected, with full coverage
  not_observed  no confirmed box, no `unsure` crop, the flat-lay check says `no`, and coverage is full
  inconclusive  everything else

Two signals must agree for a definite status. A box the verifier rejected (`no`) doesn't count for or
against an item: it was the detector guessing. A crop answered `unsure` means the item may be there, so it
blocks `not_observed`. A confirmed box that the flat-lay check contradicts (`no`) is disagreement, so the item
is inconclusive: on real unboxings the verifier confirmed product photos printed on the item's own box, which
the flat-lay check, looking at the whole table, does not count. A missing item pictured on its box must never
look observed, or an honest "missing" claim would look contradicted.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# ---------------------------------------------------------------- items


@dataclass(frozen=True)
class CropCheck:
    frame_id: str
    answer: str  # yes | no | unsure


@dataclass(frozen=True)
class ItemInput:
    item_id: str
    expected_qty: int
    checks: tuple[CropCheck, ...] = ()
    flatlay: str | None = None  # the flat-lay check's answer for this item; None if there was no flat-lay still


@dataclass(frozen=True)
class ItemDecision:
    item_id: str
    status: str
    qty_seen: int
    reason: str


def qty_seen(checks: tuple[CropCheck, ...]) -> int:
    per_frame: dict[str, int] = {}
    for c in checks:
        if c.answer == "yes":
            per_frame[c.frame_id] = per_frame.get(c.frame_id, 0) + 1
    return max(per_frame.values(), default=0)


def decide_item(item: ItemInput, full_coverage: bool) -> ItemDecision:
    def out(status: str, reason: str, seen: int = 0) -> ItemDecision:
        return ItemDecision(item.item_id, status, seen, reason)

    seen = qty_seen(item.checks)
    if seen > 0 and item.flatlay == "no":
        return out("inconclusive", "flatlay_disagrees", seen)
    if seen > 0:
        if seen >= item.expected_qty:
            return out("observed", "confirmed", seen)
        if full_coverage:
            return out("partial", "fewer_than_expected", seen)
        return out("inconclusive", "fewer_than_expected_coverage_gap", seen)
    if not full_coverage:
        return out("inconclusive", "coverage_gap")
    if any(c.answer == "unsure" for c in item.checks):
        return out("inconclusive", "verifier_unsure")
    if item.flatlay == "no":
        return out("not_observed", "rejected_boxes_not_in_flatlay" if item.checks else "not_in_flatlay")
    if item.flatlay == "yes":
        return out("inconclusive", "flatlay_only")  # the overview says yes but no box was confirmed
    return out("inconclusive", "flatlay_unsure" if item.flatlay == "unsure" else "no_flatlay_check")


# ---------------------------------------------------------------- claim


@dataclass(frozen=True)
class ProductDecision:
    status: str  # match | mismatch | inconclusive
    reason: str


def decide_main_product(answer: str | None, reason: str, has_model_number: bool,
                        model_in_text: bool | None) -> ProductDecision:
    """The main-product check (P1). `answer` is the verifier's same-product answer (None: not checked);
    `model_in_text` says whether the listed model number appears in the text read from the product (Tesseract
    plus what the model copied), None when no text was read.

      match         the verifier says it is the listed product
      mismatch      the verifier says it is a different product and says why, and the listed model number
                    is not in the text read from it (two signals, as for items)
      inconclusive  everything else, including a "no" contradicted by the model number on the box
    """
    if answer is None:
        return ProductDecision("inconclusive", "product_not_checked")
    if answer == "yes":
        return ProductDecision("match", "same_product_model_read" if model_in_text else "same_product")
    if answer == "no":
        if not reason.strip():
            return ProductDecision("inconclusive", "product_no_reason")
        if not has_model_number:
            return ProductDecision("inconclusive", "product_no_model_number")
        if model_in_text:
            return ProductDecision("inconclusive", "product_model_number_matches")
        return ProductDecision("mismatch", "different_product")
    return ProductDecision("inconclusive", "product_unsure")


@dataclass(frozen=True)
class ClaimLine:
    item_id: str
    type: str  # missing | wrong | damaged


@dataclass(frozen=True)
class ClaimOutcome:
    item_id: str
    type: str
    outcome: str  # supported | contradicted | unverified
    reason: str


@dataclass(frozen=True)
class Note:
    item_id: str
    code: str


MISSING_OUTCOME = {
    "not_observed": ("supported", "not_seen"),
    "partial": ("supported", "fewer_than_expected"),
    "observed": ("contradicted", "seen"),
    "inconclusive": ("unverified", "inconclusive"),
}


def reconcile(
    all_good: bool, lines: list[ClaimLine], decisions: dict[str, ItemDecision], main_product: str | None = None,
    main_item_id: str | None = None,
) -> tuple[list[ClaimOutcome], list[Note]]:
    """Claim outcomes per claimed item, plus gentle notes when the customer said all good but an item
    wasn't seen. `main_product` is the main-product check's status (match | mismatch | inconclusive, None if
    it didn't run); it settles a "wrong" claim only on the main item (`main_item_id`, or any item if None)."""
    outcomes: list[ClaimOutcome] = []
    for line in lines:
        d = decisions.get(line.item_id)
        if d is None:
            outcomes.append(ClaimOutcome(line.item_id, line.type, "unverified", "unknown_item"))
        elif line.type == "missing":
            outcome, reason = MISSING_OUTCOME[d.status]
            outcomes.append(ClaimOutcome(line.item_id, line.type, outcome, reason))
        elif line.type == "wrong":
            about_main = main_item_id is None or line.item_id == main_item_id
            if about_main and main_product == "mismatch":
                outcomes.append(ClaimOutcome(line.item_id, line.type, "supported", "product_mismatch"))
            elif about_main and main_product == "match":
                outcomes.append(ClaimOutcome(line.item_id, line.type, "contradicted", "product_match"))
            elif about_main and main_product == "inconclusive":
                outcomes.append(ClaimOutcome(line.item_id, line.type, "unverified", "product_inconclusive"))
            else:
                outcomes.append(ClaimOutcome(line.item_id, line.type, "unverified", "product_not_checked"))
        else:  # damaged: the pipeline has no damage check, so the reviewer judges from the footage
            outcomes.append(ClaimOutcome(line.item_id, line.type, "unverified", "damage_not_checked"))
    notes: list[Note] = []
    if all_good:
        for item_id, d in decisions.items():
            if d.status in ("not_observed", "partial"):
                notes.append(Note(item_id, f"{d.status}_but_all_good"))
    return outcomes, notes


# ---------------------------------------------------------------- evidence strength


@dataclass(frozen=True)
class EvidenceFacts:
    full_coverage: bool
    binding: str  # bound | mismatch | unverified
    pace_ok: bool
    discontinuity: bool  # interrupted, missing chunks or a long gap between chunks
    files_ok: bool  # every stored chunk re-hashed to its ledger value


@dataclass(frozen=True)
class Strength:
    level: str  # strong | moderate | weak
    weaknesses: tuple[str, ...] = field(default_factory=tuple)


def evidence_strength(f: EvidenceFacts) -> Strength:
    """Strong with no weakness, moderate with one, weak with two or more. Changed files or a parcel that
    doesn't match the order make it weak on their own."""
    weak: list[str] = []
    if not f.files_ok:
        weak.append("files_changed")
    if f.binding == "mismatch":
        weak.append("parcel_mismatch")
    elif f.binding != "bound":
        weak.append("parcel_not_bound")
    if not f.full_coverage:
        weak.append("coverage_gap")
    if not f.pace_ok:
        weak.append("pace_failed")
    if f.discontinuity:
        weak.append("discontinuity")
    if "files_changed" in weak or "parcel_mismatch" in weak or len(weak) >= 2:
        level = "weak"
    elif len(weak) == 1:
        level = "moderate"
    else:
        level = "strong"
    return Strength(level, tuple(weak))
