"""Capture sessions: start, hash-checked chunk upload, step events, finalize with a locked claim."""

from __future__ import annotations

import base64
import binascii
import hashlib
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Path, Request
from fastapi.concurrency import run_in_threadpool

from parcelproof.api.deps import Conn, CurrentUser, load_order, load_product, load_session, require
from parcelproof.api.errors import ApiError
from parcelproof.core import authz, db, storage
from parcelproof.core.config import load_pipeline_config
from parcelproof.core.crypto import sha256_file_b64, sha256_hex
from parcelproof.core.ids import new_nonce, new_ulid
from parcelproof.core.models import (
    PACKING_STEPS,
    STEPS,
    CaptureConfig,
    ChunkReceipt,
    FinalizeRequest,
    FinalizeResponse,
    SessionEventReceipt,
    SessionEventRequest,
    StartSessionRequest,
    StartSessionResponse,
    Step,
    StoredClaim,
)
from parcelproof.core.timeutil import now_iso

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _integrity_cfg() -> dict:
    return load_pipeline_config().section("integrity")


@router.post("", response_model=StartSessionResponse, status_code=201)
def start_session(body: StartSessionRequest, conn: Conn, user: CurrentUser) -> StartSessionResponse:
    if body.mode == "followup":
        raise ApiError(422, "use_followup_route", "start follow-up clips from the case page")
    order = load_order(conn, body.order_id)
    require(conn, user, "StartSession", ("Order", order["order_id"]), [authz.order_entity(order)],
            context={"mode": body.mode})
    cfg = _integrity_cfg()
    capture = CaptureConfig(**load_pipeline_config().section("capture"))
    session_id, nonce, started_at = new_ulid(), new_nonce(), now_iso()
    with db.transaction(conn):
        conn.execute(
            "INSERT INTO sessions (session_id, order_id, owner_id, mode, nonce, started_at, status)"
            " VALUES (?,?,?,?,?,?, 'open')",
            (session_id, order["order_id"], user["user_id"], body.mode, nonce, started_at),
        )
        db.audit(conn, f"User::{user['user_id']}", "session_started",
                 {"session_id": session_id, "order_id": order["order_id"], "mode": body.mode})
    return StartSessionResponse(
        session_id=session_id, nonce=nonce, started_at=started_at, mode=body.mode,
        steps=list(PACKING_STEPS if body.mode == "packing" else STEPS),
        chunk_seconds=int(cfg["chunk_seconds"]), max_chunk_bytes=int(cfg["max_chunk_bytes"]), capture=capture,
    )


def _ext_for(kind: str, content_type: str) -> str:
    ct = content_type.lower()
    if kind == "still":
        if not ct.startswith("image/jpeg"):
            raise ApiError(415, "unsupported_media", "stills must be image/jpeg")
        return "jpg"
    if ct.startswith("video/mp4"):
        return "mp4"
    if ct.startswith("video/webm"):
        return "webm"
    raise ApiError(415, "unsupported_media", "video chunks must be video/mp4 or video/webm")


def _authorize_upload(conn: sqlite3.Connection, user: dict, session_id: str) -> None:
    sess = load_session(conn, session_id)
    require(conn, user, "UploadChunk", ("Session", session_id), [authz.session_entity(sess)])


def _store_chunk(
    conn: sqlite3.Connection, user: dict, session_id: str, seq: int, segment: int, kind: str, ext: str,
    data: bytes, claimed_b64: str, received_at: str, content_type: str, step: str | None = None,
) -> ChunkReceipt:
    try:
        claimed = base64.b64decode(claimed_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ApiError(422, "bad_hash", "X-Chunk-Sha256 must be base64") from exc
    if len(claimed) != 32:
        raise ApiError(422, "bad_hash", "X-Chunk-Sha256 must be a SHA-256 digest")
    actual = hashlib.sha256(data).digest()
    actual_b64 = base64.b64encode(actual).decode()
    if actual != claimed:
        db.audit(conn, f"User::{user['user_id']}", "chunk_rejected",
                 {"session_id": session_id, "seq": seq, "reason": "checksum_mismatch", "size": len(data)})
        raise ApiError(422, "checksum_mismatch", "the bytes received don't match X-Chunk-Sha256")

    def existing_receipt() -> ChunkReceipt | None:
        row = db.row(conn, "SELECT sha256_b64, received_at FROM ledger WHERE session_id=? AND seq=?",
                     (session_id, seq))
        if row is None:
            return None
        if row["sha256_b64"] != actual_b64:
            raise ApiError(409, "seq_conflict", f"chunk {seq} was already received with different bytes")
        return ChunkReceipt(seq=seq, received_at=row["received_at"], sha256_b64=actual_b64, duplicate=True)

    if (dup := existing_receipt()) is not None:
        return dup
    path = storage.chunk_path(session_id, seq, ext)
    wrote = False
    try:
        storage.write_once(path, data)
        wrote = True
    except storage.WriteOnceError:
        if (dup := existing_receipt()) is not None:
            return dup
        # A file with no ledger row is left over from a crash between write and insert.
        # Same bytes: adopt it. Different bytes: another upload of this seq is in flight.
        if sha256_file_b64(path) != actual_b64:
            raise ApiError(409, "seq_conflict", f"chunk {seq} is being written") from None
    try:
        with db.transaction(conn):
            inserted = conn.execute(
                "INSERT INTO ledger (session_id, seq, segment, kind, step, path, sha256_b64, size, received_at)"
                " SELECT ?,?,?,?,?,?,?,?,? WHERE EXISTS"
                " (SELECT 1 FROM sessions WHERE session_id=? AND status='open')",
                (session_id, seq, segment, kind, step, storage.relative_to_data(path), actual_b64, len(data),
                 received_at, session_id),
            ).rowcount
            if inserted != 1:
                raise ApiError(409, "session_closed", "this recording was already submitted")
            if kind == "video":
                conn.execute("UPDATE sessions SET mime_type=? WHERE session_id=? AND mime_type IS NULL",
                             (content_type.split(";")[0].strip(), session_id))
    except ApiError:
        if wrote:
            path.unlink(missing_ok=True)
        raise
    except sqlite3.IntegrityError:
        if (dup := existing_receipt()) is not None:
            return dup
        raise
    return ChunkReceipt(seq=seq, received_at=received_at, sha256_b64=actual_b64)


@router.put("/{session_id}/chunks/{seq}", response_model=ChunkReceipt)
async def upload_chunk(
    session_id: str,
    request: Request,
    conn: Conn,
    user: CurrentUser,
    seq: Annotated[int, Path(ge=0, le=100_000)],
    x_chunk_sha256: Annotated[str, Header(max_length=100)],
    x_chunk_kind: Annotated[Literal["video", "still"], Header()],
    x_chunk_segment: Annotated[int, Header(ge=0, le=1000)] = 0,
    x_chunk_step: Annotated[Step | None, Header()] = None,
) -> ChunkReceipt:
    limit = int(_integrity_cfg()["max_chunk_bytes"])
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise ApiError(413, "chunk_too_large", f"chunks are limited to {limit} bytes")
    content_type = request.headers.get("content-type", "")
    ext = _ext_for(x_chunk_kind, content_type)
    await run_in_threadpool(_authorize_upload, conn, user, session_id)  # before reading up to 8 MB
    buf = bytearray()
    async for part in request.stream():
        buf += part
        if len(buf) > limit:
            raise ApiError(413, "chunk_too_large", f"chunks are limited to {limit} bytes")
    if not buf:
        raise ApiError(422, "empty_chunk", "chunk body is empty")
    received_at = now_iso()  # stamped when the last byte arrived, by the server clock
    return await run_in_threadpool(
        _store_chunk, conn, user, session_id, seq, x_chunk_segment, x_chunk_kind, ext,
        bytes(buf), x_chunk_sha256, received_at, content_type, x_chunk_step,
    )


@router.post("/{session_id}/events", response_model=SessionEventReceipt, status_code=201)
def post_event(session_id: str, body: SessionEventRequest, conn: Conn, user: CurrentUser) -> SessionEventReceipt:
    sess = load_session(conn, session_id)
    require(conn, user, "PostEvent", ("Session", session_id), [authz.session_entity(sess)])
    if body.type in ("step", "skip") and body.step is None:
        raise ApiError(422, "step_required", "step and skip events need a step")
    received_at = now_iso()
    with db.transaction(conn):
        cur = conn.execute(
            "INSERT INTO session_events (session_id, type, step, offset_ms, segment, received_at)"
            " VALUES (?,?,?,?,?,?)",
            (session_id, body.type, body.step, body.offset_ms, body.segment, received_at),
        )
        if body.type == "segment_start" and body.mime_type and not sess["mime_type"]:
            conn.execute("UPDATE sessions SET mime_type=? WHERE session_id=? AND mime_type IS NULL",
                         (body.mime_type.split(";")[0].strip(), session_id))
    return SessionEventReceipt(event_id=int(cur.lastrowid), received_at=received_at)


@router.post("/{session_id}/finalize", response_model=FinalizeResponse)
def finalize(session_id: str, body: FinalizeRequest, conn: Conn, user: CurrentUser) -> FinalizeResponse:
    sess = load_session(conn, session_id)
    require(conn, user, "Finalize", ("Session", session_id), [authz.session_entity(sess)])
    if sess["mode"] != "unboxing":
        raise ApiError(422, "unsupported_mode", f"{sess['mode']} sessions are finalized from their own flow")
    order = load_order(conn, sess["order_id"])
    product = load_product(conn, order["product_id"])
    claim = body.claim
    valid_ids = {i["item_id"] for i in product["items"]}
    ids = [c.item_id for c in claim.items]
    if unknown := sorted(set(ids) - valid_ids):
        raise ApiError(422, "unknown_item", f"not in this order: {', '.join(unknown)}")
    if len(ids) != len(set(ids)):
        raise ApiError(422, "duplicate_item", "each item can be reported once")
    if claim.all_good and claim.items:
        raise ApiError(422, "inconsistent_claim", "an 'all good' claim can't list problem items")
    if not claim.all_good and not claim.items and not (claim.note or "").strip():
        raise ApiError(422, "empty_claim", "tick the items that are wrong, or add a note")

    case_id = new_ulid()
    with db.transaction(conn):
        stated_at = now_iso()
        stored = StoredClaim(**claim.model_dump(), stated_at=stated_at)
        claim_json = db.dumps(stored.model_dump())
        updated = conn.execute(
            "UPDATE sessions SET status='finalized', finalized_at=?, case_id=? WHERE session_id=? AND status='open'",
            (stated_at, case_id, session_id),
        ).rowcount
        if updated != 1:
            raise ApiError(409, "already_finalized", "this recording was already submitted")
        conn.execute(
            "INSERT INTO cases (case_id, order_id, customer_id, seller_id, session_ids_json, claim_json,"
            " claim_stated_at, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?, 'queued', ?, ?)",
            (case_id, order["order_id"], order["customer_id"], order["seller_id"], db.dumps([session_id]),
             claim_json, stated_at, stated_at, stated_at),
        )
        conn.execute(
            "INSERT INTO jobs (job_id, case_id, status, created_at, updated_at) VALUES (?,?, 'queued', ?, ?)",
            (new_ulid(), case_id, stated_at, stated_at),
        )
        chunks = db.row(conn, "SELECT COUNT(*) AS n FROM ledger WHERE session_id=?", (session_id,))["n"]
        db.audit(conn, f"User::{user['user_id']}", "claim_locked",
                 {"session_id": session_id, "claim_sha256": sha256_hex(claim_json.encode()), "chunks": chunks},
                 case_id=case_id)
    return FinalizeResponse(case_id=case_id, claim_stated_at=stated_at, chunks_received=chunks)
