"""A locked copy of each signed manifest in Amazon S3.

After the worker signs a report, it uploads manifest.json and manifest.sig to an S3 bucket created with Object
Lock, in compliance mode: for the retention period (30 days by default) no one can overwrite or delete those
versions, not even the AWS account's root user. The manifest lists the hash of every evidence file and of the
report, so a report changed and re-signed on this machine no longer matches the locked copy. Only the manifest and
its signature leave the machine: no video, photos or names.

Optional: without PP_S3_BUCKET nothing is uploaded. An upload failure is recorded in the audit log and never
blocks a case; `scripts/archive_reports.py` uploads what is missing.

Settings (environment or .env): PP_S3_BUCKET, PP_S3_REGION (ap-south-1), PP_S3_RETENTION_DAYS (30) and
PP_AWS_PROFILE, the profile in ~/.aws/credentials whose key may only write to and read from that bucket.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any

from parcelproof.core import db, storage
from parcelproof.core.config import REPO_ROOT, _load_dotenv
from parcelproof.core.crypto import sha256_b64
from parcelproof.core.timeutil import iso, utcnow

LOCK_MODE = "COMPLIANCE"
MANIFEST, SIGNATURE = "manifest.json", "manifest.sig"

log = logging.getLogger("parcelproof.archive")


@dataclass(frozen=True)
class ArchiveSettings:
    bucket: str
    region: str = "ap-south-1"
    retention_days: int = 30
    profile: str | None = None


@dataclass(frozen=True)
class ArchiveCheck:
    status: str  # match | mismatch | unreachable
    region: str
    archived_at: str
    retain_until: str | None
    lock_mode: str | None


def archive_settings() -> ArchiveSettings | None:
    _load_dotenv(REPO_ROOT / ".env")
    bucket = os.environ.get("PP_S3_BUCKET", "").strip()
    if not bucket:
        return None
    return ArchiveSettings(
        bucket=bucket,
        region=os.environ.get("PP_S3_REGION", "").strip() or "ap-south-1",
        retention_days=int(os.environ.get("PP_S3_RETENTION_DAYS", "30")),
        profile=os.environ.get("PP_AWS_PROFILE", "").strip() or None,
    )


@lru_cache(maxsize=4)
def client_for(s: ArchiveSettings) -> Any:
    import boto3
    from botocore.config import Config

    session = boto3.Session(profile_name=s.profile, region_name=s.region)
    return session.client("s3", config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2}))


def _keys(case_id: str) -> tuple[str, str]:
    return f"cases/{case_id}/{MANIFEST}", f"cases/{case_id}/{SIGNATURE}"


def archive_case(conn: sqlite3.Connection, case_id: str, client: Any, s: ArchiveSettings, *, actor: str,
                 now: datetime | None = None) -> dict[str, Any] | None:
    """Uploads the signed manifest and its signature under a compliance lock and records where. Returns the
    record, or None if this case was archived before. Raises if S3 refuses."""
    if db.row(conn, "SELECT 1 FROM cloud_archive WHERE case_id=?", (case_id,)):
        return None
    folder = storage.case_dir(case_id)
    manifest, signature = (folder / MANIFEST).read_bytes(), (folder / SIGNATURE).read_bytes()
    now = now or utcnow()
    until = now + timedelta(days=s.retention_days)
    manifest_key, signature_key = _keys(case_id)
    versions = {}
    for key, body, ctype in ((manifest_key, manifest, "application/json"), (signature_key, signature, "text/plain")):
        r = client.put_object(Bucket=s.bucket, Key=key, Body=body, ContentType=ctype, ChecksumAlgorithm="SHA256",
                              ObjectLockMode=LOCK_MODE, ObjectLockRetainUntilDate=until)
        versions[key] = r.get("VersionId")
    record = {
        "case_id": case_id, "bucket": s.bucket, "region": s.region,
        "manifest_key": manifest_key, "manifest_version_id": versions[manifest_key],
        "signature_key": signature_key, "signature_version_id": versions[signature_key],
        "manifest_sha256_b64": sha256_b64(manifest), "lock_mode": LOCK_MODE,
        "retain_until": iso(until), "archived_at": iso(now),
    }
    with db.transaction(conn):
        conn.execute(f"INSERT INTO cloud_archive ({', '.join(record)}) VALUES ({', '.join('?' * len(record))})",
                     tuple(record.values()))
        db.audit(conn, actor, "report_archived", {
            "store": "Amazon S3", "region": s.region, "key": manifest_key,  # no bucket: it names the AWS account
            "version_id": versions[manifest_key], "lock": LOCK_MODE, "retain_until": record["retain_until"],
            "manifest_sha256_b64": record["manifest_sha256_b64"],
        }, case_id=case_id)
    return record


def archive_if_enabled(conn: sqlite3.Connection, case_id: str, *, actor: str) -> dict[str, Any] | None:
    """archive_case when a bucket is configured. Never raises: a failure goes to the audit log and the log."""
    s = archive_settings()
    if s is None:
        return None
    try:
        return archive_case(conn, case_id, client_for(s), s, actor=actor)
    except Exception as exc:  # noqa: BLE001 -- no network, bad key, S3 refusal: never block the case
        response = getattr(exc, "response", None)  # botocore ClientError carries the S3 error code
        code = response.get("Error", {}).get("Code") if isinstance(response, dict) else None
        error = f"{type(exc).__name__}: {code}" if code else type(exc).__name__
        log.warning("S3 archive failed: %s", error, extra={"case_id": case_id, "event": "archive_failed"})
        with db.transaction(conn):
            db.audit(conn, actor, "report_archive_failed", {"store": "Amazon S3", "error": error}, case_id=case_id)
        return None


def check_case(conn: sqlite3.Connection, case_id: str, client: Any, local_manifest: bytes) -> ArchiveCheck | None:
    """Compares the local signed manifest with the locked copy, using the SHA-256 checksum S3 stored at upload.
    None if the case was never archived."""
    rec = db.row(conn, "SELECT * FROM cloud_archive WHERE case_id=?", (case_id,))
    if not rec:
        return None
    args = {"Bucket": rec["bucket"], "Key": rec["manifest_key"], "ChecksumMode": "ENABLED"}
    if rec["manifest_version_id"]:
        args["VersionId"] = rec["manifest_version_id"]
    try:
        head = client.head_object(**args)
    except Exception as exc:  # noqa: BLE001 -- any S3 failure shows as unreachable on the Verify page
        log.warning("S3 check failed: %s", type(exc).__name__, extra={"case_id": case_id, "event": "archive_check"})
        return ArchiveCheck("unreachable", rec["region"], rec["archived_at"], None, None)
    until = head.get("ObjectLockRetainUntilDate")
    same = head.get("ChecksumSHA256") == sha256_b64(local_manifest) == rec["manifest_sha256_b64"]
    return ArchiveCheck("match" if same else "mismatch", rec["region"], rec["archived_at"],
                        iso(until) if isinstance(until, datetime) else None, head.get("ObjectLockMode"))


def check_if_enabled(conn: sqlite3.Connection, case_id: str, local_manifest: bytes) -> ArchiveCheck | None:
    """check_case with the client for the bucket the case was archived to. Used by the public Verify page."""
    rec = db.row(conn, "SELECT bucket, region, archived_at FROM cloud_archive WHERE case_id=?", (case_id,))
    if not rec:
        return None
    configured = archive_settings()
    try:
        client = client_for(ArchiveSettings(bucket=rec["bucket"], region=rec["region"],
                                            profile=configured.profile if configured else None))
    except Exception:  # noqa: BLE001 -- no AWS profile on this machine: unreachable, not an error page
        return ArchiveCheck("unreachable", rec["region"], rec["archived_at"], None, None)
    return check_case(conn, case_id, client, local_manifest)


def _signed_case_ids(conn: sqlite3.Connection) -> list[str]:
    return [r["case_id"] for r in db.rows(conn, "SELECT case_id FROM cases WHERE signature_b64 IS NOT NULL "
                                                "ORDER BY created_at")]


def archive_pending(conn: sqlite3.Connection, client: Any, s: ArchiveSettings, *, actor: str,
                    ) -> list[tuple[str, str]]:
    """Archives every signed case that has no locked copy yet (cases signed before a bucket was configured, or
    whose upload failed). Returns (case_id, archived | already archived | failed: <error>) per case."""
    results = []
    for case_id in _signed_case_ids(conn):
        try:
            done = archive_case(conn, case_id, client, s, actor=actor)
            results.append((case_id, "archived" if done else "already archived"))
        except Exception as exc:  # noqa: BLE001 -- report the case and carry on with the rest
            results.append((case_id, f"failed: {type(exc).__name__}"))
    return results
