"""M3 end to end on generated video: decide, report, signature, the public Verify endpoint, tamper detection
and recovery from a crash between writing the signed files and recording them."""

import base64
import json
import os

import cv2
import numpy as np
import pytest
from capture_factory import HAS_FFMPEG, make_capture, seed
from fastapi.testclient import TestClient

from parcelproof.core import db, keys, storage
from parcelproof.core.crypto import make_seal, sha256_b64, verify_raw
from parcelproof.pipeline import sign
from parcelproof.pipeline.run import run_case
from parcelproof.providers.stub import StubDetector, StubHit, StubVerifier

pytestmark = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")

# One continuous take of all six steps: no interruption, no gaps.
CLEAN_EVENTS = [
    (0, "segment_start", None, None), (0, "step", "label", 0), (0, "step", "sealed", 1000), (0, "step", "open", 2000),
    (0, "step", "unpack", 3000), (0, "step", "flatlay", 5000), (0, "step", "empty_box", 6500), (0, "stop", None, 8000),
]
CLAIM = {"all_good": False, "items": [{"item_id": "cable", "type": "missing"}, {"item_id": "earphones", "type": "missing"}],
         "note": None}


@pytest.fixture(scope="module", autouse=True)
def _seeded():
    seed()


def _seal_still(order_id: str) -> bytes:
    with db.session_scope() as conn:
        nonce = db.row(conn, "SELECT seal_nonce FROM orders WHERE order_id=?", (order_id,))["seal_nonce"]
    qr = cv2.QRCodeEncoder.create().encode(make_seal(keys.seal_secret(), order_id, nonce))
    qr = cv2.resize(qr, None, fx=10, fy=10, interpolation=cv2.INTER_NEAREST)
    page = np.full((1280, 720), 255, np.uint8)
    page[200 : 200 + qr.shape[0], 100 : 100 + qr.shape[1]] = qr
    return cv2.imencode(".jpg", cv2.cvtColor(page, cv2.COLOR_GRAY2BGR))[1].tobytes()


def _providers():
    det = StubDetector({"wall charger": StubHit((0.2, 0.2, 0.5, 0.6), 0.7)})
    ver = StubVerifier(crop={"charger": "yes"}, flatlay={"charger": "yes", "cable": "no", "earphones": "no"})
    return det, ver


def _signed_case(tmp_path, **kw):
    case_id, session_id = make_capture(tmp_path, segments=(8.0,), events=CLEAN_EVENTS, stills=("label", "flatlay"),
                                       claim=CLAIM, still_data={"label": _seal_still("ORD-1003")}, **kw)
    det, ver = _providers()
    with db.session_scope() as conn:
        summary = run_case(conn, case_id, det, ver)
    return case_id, session_id, summary


def _flip(path, offset=200):
    os.chmod(path, 0o644)
    data = bytearray(path.read_bytes())
    data[offset] ^= 0x01
    path.write_bytes(bytes(data))
    os.chmod(path, 0o444)


def test_honest_recording_gets_a_strong_signed_report(tmp_path):
    case_id, _, summary = _signed_case(tmp_path)
    assert summary["binding"] == {"status": "bound", "method": "qr"}
    assert {i: v["status"] for i, v in summary["items"].items()} == {
        "charger": "observed", "cable": "not_observed", "earphones": "not_observed", "simtool": "inconclusive"}
    assert summary["evidence_strength"] == "strong"

    with db.session_scope() as conn:
        case = db.row(conn, "SELECT * FROM cases WHERE case_id=?", (case_id,))
        events = [r["event"] for r in db.rows(conn, "SELECT event FROM audit WHERE case_id=?", (case_id,))]
    assert "report_signed" in events
    folder = storage.case_dir(case_id)
    manifest_bytes = (folder / "manifest.json").read_bytes()
    report_bytes = (folder / "report.json").read_bytes()
    assert verify_raw(keys.signing_key().public_key(), manifest_bytes, case["signature_b64"])
    manifest = json.loads(manifest_bytes)
    assert manifest["report"]["sha256_b64"] == sha256_b64(report_bytes)
    assert [c["seq"] for c in manifest["sessions"][0]["chunks"]] == [0, 1, 2]
    report = json.loads(report_bytes)
    assert [(o["item_id"], o["outcome"]) for o in report["claim_outcomes"]] == [("cable", "supported"),
                                                                               ("earphones", "supported")]
    assert "fraud" not in json.dumps(report).lower()
    assert report["quality"]["level"] == "good" and report["risk_signals"] == []
    assert not (folder / "report.json").stat().st_mode & 0o222  # read-only

    with db.session_scope() as conn, pytest.raises(Exception, match="signed report is locked"):
        conn.execute("UPDATE cases SET signature_b64='forged' WHERE case_id=?", (case_id,))


def test_one_changed_byte_anywhere_is_caught_and_named(tmp_path):
    case_id, session_id, _ = _signed_case(tmp_path)
    pub = keys.signing_key().public_key()
    assert sign.verify_stored(case_id, pub)["ok"] is True

    original = storage.session_dir(session_id) / "original-0.mp4"
    _flip(original)
    result = sign.verify_stored(case_id, pub)
    assert result["signature_ok"] is True and result["ok"] is False
    assert result["failures"] == [{"path": storage.relative_to_data(original), "ok": False, "problem": "hash_mismatch"}]
    _flip(original)  # flip it back
    assert sign.verify_stored(case_id, pub)["ok"] is True

    report = storage.case_dir(case_id) / "report.json"
    _flip(report, 10)
    assert [f["problem"] for f in sign.verify_stored(case_id, pub)["failures"]] == ["hash_mismatch"]
    _flip(report, 10)

    manifest = storage.case_dir(case_id) / "manifest.json"
    _flip(manifest, 30)
    result = sign.verify_stored(case_id, pub)
    assert result["signature_ok"] is False and result["failures"][0]["problem"] == "signature_invalid"


def test_crash_after_writing_the_signed_set_is_recovered(tmp_path, monkeypatch):
    case_id, _ = make_capture(tmp_path, segments=(8.0,), events=CLEAN_EVENTS, stills=("label", "flatlay"), claim=CLAIM)
    det, ver = _providers()

    def crash(*a, **kw):
        raise RuntimeError("power cut")

    monkeypatch.setattr(db, "audit", crash)
    with db.session_scope() as conn, pytest.raises(RuntimeError):
        run_case(conn, case_id, det, ver)
    monkeypatch.undo()
    folder = storage.case_dir(case_id)
    assert (folder / "manifest.sig").exists()
    with db.session_scope() as conn:
        assert db.row(conn, "SELECT signature_b64 FROM cases WHERE case_id=?", (case_id,))["signature_b64"] is None
        run_case(conn, case_id, det, ver)  # adopts the files written before the crash
        sig = db.row(conn, "SELECT signature_b64 FROM cases WHERE case_id=?", (case_id,))["signature_b64"]
    assert sig == (folder / "manifest.sig").read_text()


def test_verify_endpoint_reports_the_locked_s3_copy(tmp_path, monkeypatch):
    from fake_s3 import FakeS3

    from parcelproof.api.main import create_app
    from parcelproof.core import cloud_archive
    from parcelproof.core.cloud_archive import ArchiveSettings

    s3 = FakeS3()
    monkeypatch.setattr(cloud_archive, "client_for", lambda s: s3)
    archived, _, _ = _signed_case(tmp_path)
    plain, _, _ = _signed_case(tmp_path)
    with db.session_scope() as conn:
        cloud_archive.archive_case(conn, archived, s3, ArchiveSettings(bucket="pp-test-bucket"), actor="Script::archive")

    with TestClient(create_app(), base_url="http://127.0.0.1:8000") as client:
        body = client.get(f"/api/verify/{archived}").json()
        assert body["archive"]["status"] == "match" and body["archive"]["store"] == "Amazon S3"
        assert body["archive"]["lock_mode"] == "COMPLIANCE" and body["archive"]["region"] == "ap-south-1"
        assert body["archive"]["retain_until"] and "bucket" not in body["archive"]
        assert client.get(f"/api/verify/{plain}").json()["archive"] is None

        # A manifest re-signed on this machine no longer matches the locked copy.
        manifest = storage.case_dir(archived) / "manifest.json"
        _flip(manifest, offset=5)
        assert client.get(f"/api/verify/{archived}").json()["archive"]["status"] == "mismatch"
        _flip(manifest, offset=5)


def test_verify_endpoint_is_public_and_risk_signals_are_for_reviewers(tmp_path):
    from parcelproof.api.main import create_app

    signed, _, _ = _signed_case(tmp_path)
    # The default capture has an interruption, so its report carries a risk signal.
    interrupted, _ = make_capture(tmp_path, claim=CLAIM)
    unsigned, _ = make_capture(tmp_path)
    det, ver = _providers()
    with db.session_scope() as conn:
        run_case(conn, interrupted, det, ver)

    with TestClient(create_app(), base_url="http://127.0.0.1:8000") as client:
        r = client.get(f"/api/verify/{signed}")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["server_ok"] is True and body["failures"] == [] and body["files_checked"] == 5
        manifest = base64.b64decode(body["manifest_b64"])
        assert verify_raw(keys.signing_key().public_key(), manifest, body["signature_b64"])
        assert json.loads(manifest)["report"]["sha256_b64"] == sha256_b64(base64.b64decode(body["report_b64"]))
        assert client.get(f"/api/verify/{unsigned}").status_code == 404
        assert client.get("/api/verify/..%2F..%2Fetc").status_code == 404

        def login(email):
            tok = client.post("/api/auth/login", json={"email": email, "password": "parcelproof-demo"}).json()["token"]
            return {"Authorization": f"Bearer {tok}"}

        mine = client.get(f"/api/cases/{interrupted}", headers=login("asha@demo.parcelproof")).json()
        assert mine["report"]["items"] and mine["report"]["risk_signals"] == []
        theirs = client.get(f"/api/cases/{interrupted}", headers=login("meera@demo.parcelproof")).json()
        assert "interrupted" in [s["code"] for s in theirs["report"]["risk_signals"]]
