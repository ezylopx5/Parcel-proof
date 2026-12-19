"""The locked copy of each signed manifest in Amazon S3 (Object Lock, compliance mode), against a fake S3 client."""

from datetime import UTC, datetime

import pytest
from fake_s3 import FakeS3

from parcelproof.core import cloud_archive, db, storage
from parcelproof.core.cloud_archive import ArchiveSettings

NOW = datetime(2026, 12, 19, 18, 0, tzinfo=UTC)
SETTINGS = ArchiveSettings(bucket="pp-test-bucket", region="ap-south-1", retention_days=30)
CASE = "01TESTCASE0000000000000001"


@pytest.fixture()
def signed_case():
    d = storage.case_dir(CASE)
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_bytes(b'{"case_id":"01TESTCASE0000000000000001","manifest_version":1}')
    (d / "manifest.sig").write_bytes(b"c2lnbmF0dXJl")
    return d


def test_archive_puts_the_manifest_and_signature_under_a_compliance_lock(conn, signed_case):
    s3 = FakeS3()
    record = cloud_archive.archive_case(conn, CASE, s3, SETTINGS, actor="Worker::analysis", now=NOW)

    assert [p["Key"] for p in s3.puts] == [f"cases/{CASE}/manifest.json", f"cases/{CASE}/manifest.sig"]
    for put in s3.puts:
        assert put["Bucket"] == "pp-test-bucket"
        assert put["ObjectLockMode"] == "COMPLIANCE"
        assert put["ObjectLockRetainUntilDate"] == datetime(2027, 1, 18, 18, 0, tzinfo=UTC)
        assert put["ChecksumAlgorithm"] == "SHA256"
    assert s3.puts[0]["Body"] == (signed_case / "manifest.json").read_bytes()
    assert s3.puts[1]["Body"] == (signed_case / "manifest.sig").read_bytes()

    assert record["manifest_version_id"] == "v1" and record["retain_until"] == "2027-01-18T18:00:00.000Z"
    stored = db.row(conn, "SELECT * FROM cloud_archive WHERE case_id=?", (CASE,))
    assert stored["bucket"] == "pp-test-bucket" and stored["region"] == "ap-south-1"
    events = db.rows(conn, "SELECT actor, event, details_json FROM audit WHERE case_id=?", (CASE,))
    assert [(e["actor"], e["event"]) for e in events] == [("Worker::analysis", "report_archived")]
    details = db.loads(events[0]["details_json"])
    assert details["lock"] == "COMPLIANCE" and "bucket" not in details  # the bucket name includes the account ID


def test_archiving_twice_uploads_once(conn, signed_case):
    s3 = FakeS3()
    assert cloud_archive.archive_case(conn, CASE, s3, SETTINGS, actor="Worker::analysis", now=NOW)
    assert cloud_archive.archive_case(conn, CASE, s3, SETTINGS, actor="Worker::analysis", now=NOW) is None
    assert len(s3.puts) == 2


def test_the_archive_record_cannot_be_changed_or_deleted(conn, signed_case):
    cloud_archive.archive_case(conn, CASE, FakeS3(), SETTINGS, actor="Worker::analysis", now=NOW)
    with pytest.raises(Exception, match="write-once"):
        conn.execute("UPDATE cloud_archive SET bucket='other' WHERE case_id=?", (CASE,))
    with pytest.raises(Exception, match="write-once"):
        conn.execute("DELETE FROM cloud_archive WHERE case_id=?", (CASE,))


def test_check_reports_a_match_with_the_lock_date(conn, signed_case):
    s3 = FakeS3()
    cloud_archive.archive_case(conn, CASE, s3, SETTINGS, actor="Worker::analysis", now=NOW)
    check = cloud_archive.check_case(conn, CASE, s3, (signed_case / "manifest.json").read_bytes())
    assert check.status == "match"
    assert check.lock_mode == "COMPLIANCE" and check.retain_until == "2027-01-18T18:00:00.000Z"
    assert check.region == "ap-south-1" and check.archived_at == "2026-12-19T18:00:00.000Z"


def test_check_flags_a_local_manifest_that_differs_from_the_locked_copy(conn, signed_case):
    s3 = FakeS3()
    cloud_archive.archive_case(conn, CASE, s3, SETTINGS, actor="Worker::analysis", now=NOW)
    resigned = b'{"case_id":"01TESTCASE0000000000000001","manifest_version":1,"edited":true}'
    assert cloud_archive.check_case(conn, CASE, s3, resigned).status == "mismatch"


def test_check_says_unreachable_when_s3_cannot_be_asked(conn, signed_case):
    s3 = FakeS3()
    cloud_archive.archive_case(conn, CASE, s3, SETTINGS, actor="Worker::analysis", now=NOW)
    s3.fail = RuntimeError("no network")
    check = cloud_archive.check_case(conn, CASE, s3, (signed_case / "manifest.json").read_bytes())
    assert check.status == "unreachable" and check.lock_mode is None


def test_check_of_a_case_never_archived_is_none(conn, signed_case):
    assert cloud_archive.check_case(conn, CASE, FakeS3(), b"{}") is None


def test_archive_if_enabled_does_nothing_without_a_bucket(conn, signed_case, monkeypatch):
    monkeypatch.setattr(cloud_archive, "archive_settings", lambda: None)
    monkeypatch.setattr(cloud_archive, "client_for", lambda s: pytest.fail("no client without a bucket"))
    assert cloud_archive.archive_if_enabled(conn, CASE, actor="Worker::analysis") is None


def test_archive_if_enabled_records_a_failure_and_never_raises(conn, signed_case, monkeypatch):
    s3 = FakeS3()
    s3.fail = RuntimeError("AccessDenied")
    monkeypatch.setattr(cloud_archive, "archive_settings", lambda: SETTINGS)
    monkeypatch.setattr(cloud_archive, "client_for", lambda s: s3)
    assert cloud_archive.archive_if_enabled(conn, CASE, actor="Worker::analysis") is None
    events = db.rows(conn, "SELECT event, details_json FROM audit WHERE case_id=?", (CASE,))
    assert [e["event"] for e in events] == ["report_archive_failed"]
    assert db.loads(events[0]["details_json"])["error"] == "RuntimeError"
    assert db.row(conn, "SELECT 1 FROM cloud_archive WHERE case_id=?", (CASE,)) is None


def test_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("PP_S3_BUCKET", "")
    assert cloud_archive.archive_settings() is None
    monkeypatch.setenv("PP_S3_BUCKET", "parcelproof-reports-1")
    monkeypatch.setenv("PP_S3_RETENTION_DAYS", "7")
    monkeypatch.setenv("PP_AWS_PROFILE", "parcelproof")
    monkeypatch.delenv("PP_S3_REGION", raising=False)
    assert cloud_archive.archive_settings() == ArchiveSettings(
        bucket="parcelproof-reports-1", region="ap-south-1", retention_days=7, profile="parcelproof")


def test_archive_pending_uploads_every_signed_case_not_yet_archived(conn, signed_case, monkeypatch):
    s3 = FakeS3()
    monkeypatch.setattr(cloud_archive, "_signed_case_ids", lambda c: [CASE, "01TESTCASE0000000000000002"])
    results = cloud_archive.archive_pending(conn, s3, SETTINGS, actor="Script::archive")
    assert results == [(CASE, "archived"), ("01TESTCASE0000000000000002", "failed: FileNotFoundError")]
    assert cloud_archive.archive_pending(conn, s3, SETTINGS, actor="Script::archive")[0] == (CASE, "already archived")
