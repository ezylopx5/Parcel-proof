"""decide.py: one test per row of the rules tables in AGENTS.md section 6."""

import pytest

from parcelproof.pipeline.decide import (
    ClaimLine,
    CropCheck,
    EvidenceFacts,
    ItemDecision,
    ItemInput,
    decide_item,
    evidence_strength,
    qty_seen,
    reconcile,
)


def item(checks=(), flatlay=None, qty=1):
    return ItemInput("remote", qty, tuple(CropCheck(f, a) for f, a in checks), flatlay)


# ---------------------------------------------------------------- per-item status


def test_observed_needs_a_confirmed_box():
    d = decide_item(item([("still-9", "yes"), ("s0-1", "no")], flatlay="yes"), full_coverage=True)
    assert (d.status, d.qty_seen, d.reason) == ("observed", 1, "confirmed")


@pytest.mark.parametrize("qty", [1, 2])
def test_a_confirmed_box_the_flatlay_contradicts_is_inconclusive(qty):
    # The blackhead remover's photo on its own box was confirmed as the device; the flat-lay check, seeing the
    # whole table, said no for a box-art-only photo. A missing item pictured on its box must not look observed.
    d = decide_item(item([("still-50", "yes"), ("still-51", "yes")], flatlay="no", qty=qty), full_coverage=True)
    assert (d.status, d.qty_seen, d.reason) == ("inconclusive", 1, "flatlay_disagrees")


def test_observed_even_without_full_coverage():
    assert decide_item(item([("s0-1", "yes")]), full_coverage=False).status == "observed"


def test_quantity_is_the_most_confirmed_boxes_in_one_frame():
    checks = [("still-9", "yes"), ("still-9", "yes"), ("s0-1", "yes"), ("still-9", "no")]
    assert qty_seen(tuple(CropCheck(f, a) for f, a in checks)) == 2
    assert decide_item(item(checks, qty=2), full_coverage=True).status == "observed"


def test_partial_when_fewer_than_expected_with_full_coverage():
    d = decide_item(item([("still-9", "yes")], qty=2), full_coverage=True)
    assert (d.status, d.qty_seen, d.reason) == ("partial", 1, "fewer_than_expected")


def test_fewer_than_expected_without_full_coverage_is_inconclusive():
    d = decide_item(item([("still-9", "yes")], qty=2), full_coverage=False)
    assert (d.status, d.reason) == ("inconclusive", "fewer_than_expected_coverage_gap")


def test_not_observed_needs_flatlay_no_and_full_coverage():
    d = decide_item(item([], flatlay="no"), full_coverage=True)
    assert (d.status, d.qty_seen, d.reason) == ("not_observed", 0, "not_in_flatlay")


def test_rejected_detector_guesses_do_not_block_not_observed():
    # The phone that Grounding DINO called a SIM tool: the verifier said no, the flat-lay says no.
    d = decide_item(item([("still-57", "no"), ("s0-1", "no")], flatlay="no"), full_coverage=True)
    assert (d.status, d.reason) == ("not_observed", "rejected_boxes_not_in_flatlay")


def test_coverage_gap_makes_an_unseen_item_inconclusive():
    d = decide_item(item([], flatlay="no"), full_coverage=False)
    assert (d.status, d.reason) == ("inconclusive", "coverage_gap")


def test_an_unsure_crop_blocks_not_observed():
    d = decide_item(item([("still-57", "no"), ("s0-1", "unsure")], flatlay="no"), full_coverage=True)
    assert (d.status, d.reason) == ("inconclusive", "verifier_unsure")


def test_flatlay_yes_without_a_confirmed_box_is_disagreement():
    d = decide_item(item([], flatlay="yes"), full_coverage=True)
    assert (d.status, d.reason) == ("inconclusive", "flatlay_only")


@pytest.mark.parametrize("flatlay,reason", [("unsure", "flatlay_unsure"), (None, "no_flatlay_check")])
def test_flatlay_unsure_or_missing_is_inconclusive(flatlay, reason):
    d = decide_item(item([], flatlay=flatlay), full_coverage=True)
    assert (d.status, d.reason) == ("inconclusive", reason)


# ---------------------------------------------------------------- claim reconciliation


def decisions(**statuses):
    return {k: ItemDecision(k, v, 1 if v in ("observed", "partial") else 0, "x") for k, v in statuses.items()}


@pytest.mark.parametrize("status,outcome", [
    ("not_observed", "supported"),
    ("partial", "supported"),
    ("observed", "contradicted"),
    ("inconclusive", "unverified"),
])
def test_missing_item_claims(status, outcome):
    outcomes, notes = reconcile(False, [ClaimLine("remote", "missing")], decisions(remote=status))
    assert [o.outcome for o in outcomes] == [outcome] and notes == []


@pytest.mark.parametrize("main_product,outcome", [("mismatch", "supported"), ("match", "contradicted"),
                                                  (None, "unverified")])
def test_wrong_product_claims(main_product, outcome):
    outcomes, _ = reconcile(False, [ClaimLine("heater", "wrong")], decisions(heater="observed"), main_product)
    assert outcomes[0].outcome == outcome


def test_damage_is_left_to_the_reviewer():
    outcomes, _ = reconcile(False, [ClaimLine("heater", "damaged")], decisions(heater="observed"))
    assert (outcomes[0].outcome, outcomes[0].reason) == ("unverified", "damage_not_checked")


def test_all_good_with_an_unseen_item_gets_a_gentle_note():
    outcomes, notes = reconcile(True, [], decisions(heater="observed", remote="not_observed", cord="inconclusive"))
    assert outcomes == [] and [(n.item_id, n.code) for n in notes] == [("remote", "not_observed_but_all_good")]


def test_claim_for_an_item_not_on_the_order():
    outcomes, _ = reconcile(False, [ClaimLine("toaster", "missing")], decisions(heater="observed"))
    assert (outcomes[0].outcome, outcomes[0].reason) == ("unverified", "unknown_item")


# ---------------------------------------------------------------- evidence strength


def facts(**kw):
    base = {"full_coverage": True, "binding": "bound", "pace_ok": True, "discontinuity": False, "files_ok": True}
    return EvidenceFacts(**{**base, **kw})


def test_strength_strong_moderate_weak():
    assert evidence_strength(facts()).level == "strong"
    one = evidence_strength(facts(binding="unverified"))
    assert (one.level, one.weaknesses) == ("moderate", ("parcel_not_bound",))
    assert evidence_strength(facts(binding="unverified", discontinuity=True)).level == "weak"


@pytest.mark.parametrize("kw", [{"files_ok": False}, {"binding": "mismatch"}])
def test_changed_files_or_another_parcel_is_weak_on_its_own(kw):
    assert evidence_strength(facts(**kw)).level == "weak"
