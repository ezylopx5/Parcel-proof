"""P1 main-product check: the pure rule, claim reconciliation scoped to the main item, prompt parsing and
model-number matching."""

import pytest

from parcelproof.pipeline.decide import ClaimLine, ItemDecision, decide_main_product, reconcile
from parcelproof.pipeline.prompts import parse_product
from parcelproof.pipeline.verify import main_item, model_in_text


@pytest.mark.parametrize(("answer", "reason", "has_model", "in_text", "status", "code"), [
    ("yes", "", True, None, "match", "same_product"),
    ("yes", "", True, True, "match", "same_product_model_read"),
    ("no", "it is a fan, not a heater", True, False, "mismatch", "different_product"),
    ("no", "it is a fan, not a heater", True, None, "mismatch", "different_product"),  # no text read: lacks it
    ("no", "it is a fan", True, True, "inconclusive", "product_model_number_matches"),  # two signals disagree
    ("no", "  ", True, False, "inconclusive", "product_no_reason"),
    ("no", "different", False, None, "inconclusive", "product_no_model_number"),
    ("unsure", "blurry", True, None, "inconclusive", "product_unsure"),
    (None, "", True, None, "inconclusive", "product_not_checked"),
])
def test_main_product_rule(answer, reason, has_model, in_text, status, code):
    d = decide_main_product(answer, reason, has_model, in_text)
    assert (d.status, d.reason) == (status, code)


DECISIONS = {"heater": ItemDecision("heater", "observed", 1, "confirmed"),
             "remote": ItemDecision("remote", "observed", 1, "confirmed")}


@pytest.mark.parametrize(("main", "outcome", "code"), [
    ("mismatch", "supported", "product_mismatch"),
    ("match", "contradicted", "product_match"),
    ("inconclusive", "unverified", "product_inconclusive"),
    (None, "unverified", "product_not_checked"),
])
def test_wrong_claim_on_the_main_item(main, outcome, code):
    out, _ = reconcile(False, [ClaimLine("heater", "wrong")], DECISIONS, main_product=main, main_item_id="heater")
    assert (out[0].outcome, out[0].reason) == (outcome, code)


def test_product_check_doesnt_settle_other_items():
    out, _ = reconcile(False, [ClaimLine("remote", "wrong")], DECISIONS, main_product="mismatch", main_item_id="heater")
    assert (out[0].outcome, out[0].reason) == ("unverified", "product_not_checked")


def test_parse_product():
    a = parse_product('{"product_seen": "a tower fan", "text_seen": "FX-10", "same_product": "no", "reason": "fan"}')
    assert (a.answer, a.product_seen, a.text_seen, a.error) == ("no", "a tower fan", "FX-10", None)
    assert parse_product("not json").answer == "unsure" and parse_product("not json").error == "invalid_json"
    assert parse_product('{"same_product": "maybe"}').error == "invalid_answer"


def test_model_number_matching_tolerates_ocr_misreads():
    assert model_in_text("Model: DH 2OOO room heater", "DH-2000")  # O read for 0, space for hyphen
    assert model_in_text("WGH6 gift set", "WGH-6")
    assert model_in_text("FX-10 tower fan", "DH-2000") is False
    assert model_in_text("", "DH-2000") is None and model_in_text("text", None) is None


def test_main_item_is_the_first_critical_item():
    items = [{"item_id": "remote"}, {"item_id": "heater", "critical": True}]
    assert main_item(items)["item_id"] == "heater"
    assert main_item([{"item_id": "a"}])["item_id"] == "a" and main_item([]) is None
