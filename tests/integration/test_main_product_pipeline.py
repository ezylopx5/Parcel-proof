"""P1 main-product check through the pipeline: a "wrong product" claim is supported, contradicted or left
unverified depending on the verifier and the model number read from the product."""

import pytest
from capture_factory import HAS_FFMPEG, make_capture, seed

from parcelproof.core import db, storage
from parcelproof.core.models import Report
from parcelproof.pipeline.run import analyse_case, run_case
from parcelproof.providers.stub import StubDetector, StubHit, StubVerifier

pytestmark = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")

EVENTS = [
    (0, "segment_start", None, None), (0, "step", "label", 0), (0, "step", "sealed", 1000), (0, "step", "open", 2000),
    (0, "step", "unpack", 3000), (0, "step", "flatlay", 5000), (0, "step", "empty_box", 6500), (0, "stop", None, 8000),
]
WRONG = {"all_good": False, "items": [{"item_id": "charger", "type": "wrong"}], "note": None}  # charger: main item


@pytest.fixture(scope="module")
def case_id(tmp_path_factory):
    seed()
    cid, _ = make_capture(tmp_path_factory.mktemp("product"), segments=(8.0,), events=EVENTS, stills=("flatlay",),
                          claim=WRONG)
    return cid


def _run(case_id, **verifier):
    """Each answer set gets its own model id: answers are cached per model, as they should be."""
    det = StubDetector({"wall charger": StubHit((0.2, 0.2, 0.5, 0.6), 0.7)})
    ver = StubVerifier(crop={"charger": "yes"}, model_id=f"stub-{sorted(verifier.items())}", **verifier)
    with db.session_scope() as conn:
        return analyse_case(conn, case_id, det, ver)


def test_different_product_supports_a_wrong_claim(case_id):
    a = _run(case_id, product="no", product_reason="it is a power bank, not a wall charger")
    assert a.main_product["status"] == "mismatch" and a.main_product["item_id"] == "charger"
    assert a.verification["main_product"]["source"] == "crop"  # the confirmed charger crop, not the whole table
    assert (a.outcomes[0].outcome, a.outcomes[0].reason) == ("supported", "product_mismatch")


def test_listed_product_contradicts_it(case_id):
    a = _run(case_id, product="yes")
    assert (a.outcomes[0].outcome, a.outcomes[0].reason) == ("contradicted", "product_match")


def test_model_number_on_the_box_overrules_a_doubtful_no(case_id):
    a = _run(case_id, product="no", product_reason="looks different", product_text="C20")
    assert a.main_product["status"] == "inconclusive" and a.outcomes[0].outcome == "unverified"


def test_signed_report_carries_the_check(case_id):
    det = StubDetector({"wall charger": StubHit((0.2, 0.2, 0.5, 0.6), 0.7)})
    ver = StubVerifier(crop={"charger": "yes"}, product="no", product_reason="it is a power bank", model_id="stub-sign")
    with db.session_scope() as conn:
        run_case(conn, case_id, det, ver)
        report = db.loads(db.row(conn, "SELECT outcomes_json FROM cases WHERE case_id=?", (case_id,))["outcomes_json"])
    assert report  # outcomes stored with the signature
    with db.session_scope() as conn:
        path = db.row(conn, "SELECT report_path FROM cases WHERE case_id=?", (case_id,))["report_path"]
    r = Report.model_validate_json(storage.from_data(path).read_bytes())
    assert r.main_product.status == "mismatch" and "different" in r.main_product.explanation
    assert r.claim_outcomes[0].outcome == "supported" and r.pipeline_version == "0.3.0"
