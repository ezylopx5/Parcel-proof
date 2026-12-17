"""Cases: status, the locked claim and, once signed, the report and the assistant's explanation.

Customers and reviewers see different cuts of the same case, decided by Cedar: risk signals, the reviewer brief,
step marks and the 30-day claim count need `ViewRiskSignals`, which only the seller's reviewers have.
"""

import json
import logging
from datetime import timedelta

from fastapi import APIRouter
from pydantic import ValidationError

from parcelproof.api.deps import Conn, CurrentUser, load_case, load_order, load_product, require
from parcelproof.api.errors import ApiError
from parcelproof.api.routers.media import case_media
from parcelproof.core import authz, db, storage
from parcelproof.core.models import (
    CaseDecision,
    CaseOut,
    CatalogItem,
    Report,
    SendNoticeRequest,
    SendNoticeResponse,
    StepMark,
    StoredClaim,
)
from parcelproof.core.notify import notify_reviewers
from parcelproof.core.timeutil import iso, now_iso, utcnow

log = logging.getLogger("parcelproof.api")

HOST_WAITING = "model_host_unavailable"  # jobs.last_error prefix set by the worker
CUSTOMER_AGENT_KEYS = ("customer_summary", "suggestions", "followups", "source")

router = APIRouter(prefix="/api/cases", tags=["cases"])


def is_reviewer_view(user: dict, case: dict) -> bool:
    return authz.authorize(("User", user["user_id"]), "ViewRiskSignals", ("Case", case["case_id"]),
                           [authz.user_entity(user), authz.case_entity(case)]).allowed


def step_marks(session_ids: list[str]) -> list[StepMark]:
    """Where each guided step starts in the first session's playback video (from frames.json)."""
    if not session_ids:
        return []
    path = storage.derived_session_dir(session_ids[0]) / "frames.json"
    try:
        frames = json.loads(path.read_bytes())["frames"]
    except (OSError, ValueError, KeyError):
        return []
    first: dict[str, float] = {}
    for f in frames:
        if f.get("source") == "video" and f.get("playback_ms") is not None and f.get("step"):
            t = f["playback_ms"] / 1000
            first[f["step"]] = min(first.get(f["step"], t), t)
    return [StepMark(step=s, t=round(t, 1)) for s, t in sorted(first.items(), key=lambda kv: kv[1])]


def claims_30d(conn, customer_id: str) -> int:
    since = iso(utcnow() - timedelta(days=30))
    found = db.row(conn, "SELECT COUNT(*) AS n FROM cases WHERE customer_id=? AND created_at>=?", (customer_id, since))
    return int(found["n"]) if found else 0


@router.get("/{case_id}", response_model=CaseOut)
def get_case(case_id: str, conn: Conn, user: CurrentUser) -> CaseOut:
    case = load_case(conn, case_id)
    require(conn, user, "ViewCase", ("Case", case_id), [authz.case_entity(case)], case_id=case_id)
    product = load_product(conn, load_order(conn, case["order_id"])["product_id"])
    job = db.row(conn, "SELECT status, last_error FROM jobs WHERE case_id=? ORDER BY created_at DESC LIMIT 1",
                 (case_id,))
    waiting = bool(job and job["status"] == "queued" and (job["last_error"] or "").startswith(HOST_WAITING))
    reviewer = is_reviewer_view(user, case)
    session_ids = db.loads(case["session_ids_json"], [])
    report = None
    if case["report_path"]:
        try:
            report = Report.model_validate_json(storage.from_data(case["report_path"]).read_bytes())
        except (OSError, ValidationError):
            log.exception("report unreadable", extra={"case_id": case_id, "event": "report_unreadable"})
        if report is not None and not reviewer:
            report = report.model_copy(update={"risk_signals": []})
    agent_output = db.loads(case["agent_output_json"])
    if agent_output and not reviewer:
        agent_output = {k: agent_output[k] for k in CUSTOMER_AGENT_KEYS if k in agent_output}
    decision = db.loads(case["decision_json"])
    return CaseOut(
        case_id=case_id, order_id=case["order_id"], title=product["title"], status=case["status"],
        created_at=case["created_at"], items=[CatalogItem(**i) for i in product["items"]],
        claim=StoredClaim(**db.loads(case["claim_json"])),
        evidence_strength=case["evidence_strength"], notice_draft=case["notice_draft"],
        notice_sent_at=case["notice_sent_at"], waiting_for_model_host=waiting, report=report,
        agent_output=agent_output, decision=CaseDecision(**decision) if decision else None,
        media=case_media(case, session_ids) if case["status"] == "ready" else {},
        viewer_role="reviewer" if reviewer else "customer",
        step_marks=step_marks(session_ids) if reviewer and case["status"] == "ready" else [],
        claims_30d=claims_30d(conn, case["customer_id"]) if reviewer else None,
    )


@router.post("/{case_id}/send", response_model=SendNoticeResponse)
def send_notice(case_id: str, body: SendNoticeRequest, conn: Conn, user: CurrentUser) -> SendNoticeResponse:
    """The customer sends the drafted notice to the seller. Nothing is sent without this tap (ADR-008)."""
    case = load_case(conn, case_id)
    require(conn, user, "SendNotice", ("Case", case_id), [authz.case_entity(case)], case_id=case_id)
    if case["status"] != "ready":
        raise ApiError(409, "not_ready", "the evidence report isn't ready yet")
    if case["notice_sent_at"]:
        raise ApiError(409, "already_sent", "this notice was already sent")
    text = (body.text or case["notice_draft"] or "").strip()
    if not text:
        raise ApiError(409, "no_notice", "there is no notice to send for this case")
    now = now_iso()
    with db.transaction(conn):
        updated = conn.execute(
            "UPDATE cases SET notice_draft=?, notice_sent_at=?, updated_at=? WHERE case_id=? AND notice_sent_at IS NULL",
            (text, now, now, case_id),
        ).rowcount
        if not updated:
            raise ApiError(409, "already_sent", "this notice was already sent")
        db.audit(conn, f"User::{user['user_id']}", "notice_sent",
                 {"chars": len(text), "edited": body.text is not None}, case_id=case_id)
        notify_reviewers(conn, case["seller_id"], "claim_received",
                         f"New claim on order {case['order_id']}: {text[:160]}", case_id)
    return SendNoticeResponse(notice_sent_at=now)
