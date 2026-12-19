"""The pipeline on generated video: seal, assemble, frames, coverage, detect and verify (stubs), decide,
annotate, report and signature, and the worker's lease, retry and model-host-wait rules."""

import os
import stat

import pytest
from capture_factory import HAS_FFMPEG, make_capture, seed

from parcelproof.core import db, storage
from parcelproof.core.crypto import chain_head
from parcelproof.pipeline.context import load_context, read_json
from parcelproof.pipeline.ledger import pace_check, seal_session
from parcelproof.pipeline.media import probe
from parcelproof.pipeline.run import analyse_case, run_case
from parcelproof.providers.base import ModelHostUnavailable
from parcelproof.providers.stub import StubDetector, StubHit, StubVerifier
from parcelproof.worker import main as worker

pytestmark = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")


@pytest.fixture(scope="module", autouse=True)
def _seeded():
    seed()


def _detector():
    return StubDetector({"wall charger": StubHit((0.2, 0.2, 0.5, 0.6), 0.7), "earphones": StubHit((0.6, 0.1, 0.9, 0.4), 0.28)})


def test_full_run_on_generated_capture(tmp_path):
    case_id, session_id = make_capture(tmp_path)
    det = _detector()
    with db.session_scope() as conn:
        summary = run_case(conn, case_id, det)

    assert summary["integrity"] == {"files_ok": True, "missing_seq": [], "arrival_gaps": 0, "interruptions": 1,
                                    "pace_ok": True}
    out = storage.derived_case_dir(case_id)
    integrity = read_json(out / "integrity.json")
    assert [o["segment"] for o in integrity["originals"]] == [0, 1]
    for o in integrity["originals"]:
        path = storage.from_data(o["path"])
        assert o["matches_chunks"] and not path.stat().st_mode & stat.S_IWUSR  # write-once evidence
    assert abs(probe(storage.from_data(integrity["playback"]))["duration_s"] - 14.0) < 0.5

    frames = read_json(storage.derived_session_dir(session_id) / "frames.json")["frames"]
    video = [f for f in frames if f["source"] == "video"]
    assert len(video) == 28  # 14 s at 2 fps
    assert {f["step"] for f in video} == {"label", "sealed", "open", "unpack", "flatlay", "empty_box"}
    assert all(storage.from_data(f["path"]).exists() == f["selected"] for f in video)  # unselected deleted
    assert any(f["source"] == "still" and f["step"] == "flatlay" for f in frames)

    coverage = read_json(out / "coverage.json")
    assert coverage["full"] is True

    detections = read_json(out / "detections.json")
    assert detections["prompt"].startswith("charger . wall charger . power adapter .")
    charger = detections["items"]["charger"]
    assert charger["frames_with_box"] and set(charger["steps_with_box"]) <= {"unpack", "flatlay", "empty_box"}
    assert detections["items"]["earphones"]["best"] is None  # 0.28 is under the 0.30 threshold
    assert detections["items"]["simtool"]["best"] is None
    assert summary["annotated"] and all(storage.from_data(p).exists() for p in summary["annotated"])

    # Stub verifier: crops `yes`, flat-lay `unsure`. Charger confirmed; the rest can't be ruled out.
    assert summary["items"]["charger"] == {"status": "observed", "qty_seen": 1, "reason": "confirmed"}
    assert summary["items"]["earphones"]["status"] == "inconclusive"
    assert summary["binding"]["status"] == "unverified" and summary["evidence_strength"] == "weak"

    # Analysing again: originals reused; frames, detections and verifier answers come from the caches.
    calls = det.calls
    ver = StubVerifier()
    with db.session_scope() as conn:
        again = analyse_case(conn, case_id, det, ver)
        assert run_case(conn, case_id, det, ver)["already_signed"] is True  # signed once, never again
    assert det.calls == calls and ver.calls == 0
    assert {i: d.status for i, d in again.decisions.items()} == {i: v["status"] for i, v in summary["items"].items()}


def test_seal_finds_tampering_gaps_and_builds_the_chain(tmp_path):
    case_id, session_id = make_capture(tmp_path, segments=(4.0,), stills=("flatlay", "label"))
    with db.session_scope() as conn:
        ctx = load_context(conn, case_id)
        sess = ctx.main
        rows = sess.chunks
        clean = seal_session(sess, {"max_gap_seconds": 10})
        assert clean["files_ok"] and clean["chain_head"] == chain_head(
            session_id, sess.row["nonce"], sess.row["started_at"],
            [(r["seq"], r["sha256_b64"], r["received_at"]) for r in rows])

        # Flip one byte of a stored chunk, and lose another chunk's ledger row.
        victim = storage.from_data(rows[0]["path"])
        os.chmod(victim, 0o644)
        data = bytearray(victim.read_bytes())
        data[100] ^= 0xFF
        victim.write_bytes(bytes(data))
        conn.execute("DELETE FROM ledger WHERE session_id=? AND seq=1", (session_id,))
        sess = load_context(conn, case_id).main
        tampered = seal_session(sess, {"max_gap_seconds": 10})
    assert tampered["file_problems"] == [{"seq": 0, "problem": "hash_mismatch"}]
    assert tampered["missing_seq"] == [1]
    assert tampered["chain_head"] != clean["chain_head"]


def test_pace_check():
    assert pace_check(60.0, 62.0, 5)["ok"] is True
    assert pace_check(20.0, 60.0, 5)["ok"] is False  # 60 s of video arrived in 20 s: not filmed live


# ---------------------------------------------------------------- worker


def _job(conn, case_id):
    return db.row(conn, "SELECT * FROM jobs WHERE case_id=?", (case_id,))


def _drain_other_jobs(conn, keep_case_id):
    conn.execute("UPDATE jobs SET status='done' WHERE case_id<>? AND status IN ('queued', 'running')", (keep_case_id,))


def test_worker_runs_a_job_to_done(tmp_path, monkeypatch):
    case_id, _ = make_capture(tmp_path, segments=(4.0,))
    monkeypatch.setattr(worker, "run_case", lambda conn, cid, det=None: run_case(conn, cid, _detector()))
    with db.session_scope() as conn:
        _drain_other_jobs(conn, case_id)
        job = worker.claim_job(conn)
        assert job["case_id"] == case_id and job["attempts"] == 1
        assert worker.claim_job(conn) is None  # leased: nobody else gets it
        assert db.row(conn, "SELECT status FROM cases WHERE case_id=?", (case_id,))["status"] == "analyzing"
        assert worker.process_job(conn, job) == "done"
        assert _job(conn, case_id)["status"] == "done"
        case = db.row(conn, "SELECT status, signature_b64, report_path FROM cases WHERE case_id=?", (case_id,))
        assert case["status"] == "ready" and case["signature_b64"] and case["report_path"]
        events = [r["event"] for r in db.rows(conn, "SELECT event FROM audit WHERE case_id=?", (case_id,))]
        assert "analysis_done" in events


def test_worker_locks_a_copy_of_the_signed_manifest_in_s3(tmp_path, monkeypatch):
    from fake_s3 import FakeS3

    from parcelproof.core import cloud_archive

    s3 = FakeS3()
    monkeypatch.setenv("PP_S3_BUCKET", "pp-test-bucket")
    monkeypatch.setattr(cloud_archive, "client_for", lambda s: s3)
    case_id, _ = make_capture(tmp_path, segments=(4.0,))
    monkeypatch.setattr(worker, "run_case", lambda conn, cid, det=None: run_case(conn, cid, _detector()))
    with db.session_scope() as conn:
        _drain_other_jobs(conn, case_id)
        assert worker.process_job(conn, worker.claim_job(conn)) == "done"
        assert [p["Key"] for p in s3.puts] == [f"cases/{case_id}/manifest.json", f"cases/{case_id}/manifest.sig"]
        assert s3.puts[0]["Body"] == (storage.case_dir(case_id) / "manifest.json").read_bytes()
        events = [r["event"] for r in db.rows(conn, "SELECT event FROM audit WHERE case_id=?", (case_id,))]
        assert "report_archived" in events and db.row(conn, "SELECT status FROM cases WHERE case_id=?",
                                                       (case_id,))["status"] == "ready"


def test_worker_finishes_the_case_when_s3_refuses(tmp_path, monkeypatch):
    from fake_s3 import FakeS3

    from parcelproof.core import cloud_archive

    s3 = FakeS3()
    s3.fail = RuntimeError("AccessDenied")
    monkeypatch.setenv("PP_S3_BUCKET", "pp-test-bucket")
    monkeypatch.setattr(cloud_archive, "client_for", lambda s: s3)
    case_id, _ = make_capture(tmp_path, segments=(4.0,))
    monkeypatch.setattr(worker, "run_case", lambda conn, cid, det=None: run_case(conn, cid, _detector()))
    with db.session_scope() as conn:
        _drain_other_jobs(conn, case_id)
        assert worker.process_job(conn, worker.claim_job(conn)) == "done"
        assert db.row(conn, "SELECT status FROM cases WHERE case_id=?", (case_id,))["status"] == "ready"
        events = [r["event"] for r in db.rows(conn, "SELECT event FROM audit WHERE case_id=?", (case_id,))]
        assert "report_archive_failed" in events and "report_archived" not in events


def test_worker_waits_for_the_model_host_without_using_attempts(tmp_path, monkeypatch):
    case_id, _ = make_capture(tmp_path, segments=(3.0,))

    def down(conn, cid, det=None):
        raise ModelHostUnavailable("tunnel down")

    monkeypatch.setattr(worker, "run_case", down)
    with db.session_scope() as conn:
        _drain_other_jobs(conn, case_id)
        job = worker.claim_job(conn)
        assert worker.process_job(conn, job) == "waiting"
        row = _job(conn, case_id)
        assert row["status"] == "queued" and row["attempts"] == 0
        assert row["last_error"].startswith(worker.HOST_WAITING) and row["not_before"] > row["updated_at"]
        assert worker.claim_job(conn) is None  # not before HOST_WAIT_S


def test_worker_retries_then_fails_the_case(tmp_path, monkeypatch):
    case_id, _ = make_capture(tmp_path, segments=(3.0,))

    def broken(conn, cid, det=None):
        raise RuntimeError("ffmpeg exploded")

    monkeypatch.setattr(worker, "run_case", broken)
    with db.session_scope() as conn:
        _drain_other_jobs(conn, case_id)
        outcomes = []
        for _ in range(worker.MAX_ATTEMPTS):
            conn.execute("UPDATE jobs SET not_before=NULL WHERE case_id=?", (case_id,))  # skip the back-off
            outcomes.append(worker.process_job(conn, worker.claim_job(conn)))
        assert outcomes == ["retry", "retry", "failed"]
        assert _job(conn, case_id)["status"] == "failed"
        assert db.row(conn, "SELECT status FROM cases WHERE case_id=?", (case_id,))["status"] == "failed"


def test_stale_lease_is_reclaimed(tmp_path):
    case_id, _ = make_capture(tmp_path, segments=(3.0,))
    with db.session_scope() as conn:
        _drain_other_jobs(conn, case_id)
        job = worker.claim_job(conn)
        conn.execute("UPDATE jobs SET locked_at='2000-01-01T00:00:00.000Z' WHERE job_id=?", (job["job_id"],))
        again = worker.claim_job(conn)
        assert again["job_id"] == job["job_id"] and again["attempts"] == 2
