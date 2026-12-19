"""Public verification of a signed evidence report: no login, so a seller or anyone holding the case link can
check it. Returns the exact signed bytes (base64) for the browser to verify with WebCrypto, plus the
server's own re-hash of every file the manifest lists, and whether the manifest still matches its locked copy in
Amazon S3 (core/cloud_archive.py)."""

from __future__ import annotations

import base64
import re

from fastapi import APIRouter

from parcelproof.api.deps import Conn
from parcelproof.api.errors import not_found
from parcelproof.core import cloud_archive, db, keys, storage
from parcelproof.core.models import ArchiveOut, VerifyFileCheck, VerifyResponse
from parcelproof.pipeline.sign import REPORT, verify_stored

router = APIRouter(prefix="/api/verify", tags=["verify"])
_ULID = re.compile(r"^[0-9A-Z]{26}$")


@router.get("/{case_id}", response_model=VerifyResponse)
def verify_case(case_id: str, conn: Conn) -> VerifyResponse:
    if not _ULID.match(case_id):
        raise not_found("signed report")
    case = db.row(conn, "SELECT signature_b64 FROM cases WHERE case_id=?", (case_id,))
    if not case or not case["signature_b64"]:
        raise not_found("signed report")
    result = verify_stored(case_id, keys.signing_key().public_key(), case["signature_b64"])
    try:
        report_bytes = (storage.case_dir(case_id) / REPORT).read_bytes()
    except FileNotFoundError:
        report_bytes = b""
    check = cloud_archive.check_if_enabled(conn, case_id, result["manifest_bytes"])
    return VerifyResponse(
        case_id=case_id,
        manifest_b64=base64.b64encode(result["manifest_bytes"]).decode(),
        signature_b64=result["signature"],
        report_b64=base64.b64encode(report_bytes).decode(),
        public_key_pem=keys.public_pem(),
        fingerprint=keys.fingerprint(),
        server_ok=result["ok"],
        files_checked=result["files_checked"],
        failures=[VerifyFileCheck(**f) for f in result["failures"]],
        archive=ArchiveOut(status=check.status, region=check.region, archived_at=check.archived_at,
                           lock_mode=check.lock_mode, retain_until=check.retain_until) if check else None,
    )
