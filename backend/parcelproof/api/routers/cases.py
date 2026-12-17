"""Cases: status, the locked claim and, once signed, the report. Risk signals in the report are for
reviewers only (Cedar `ViewRiskSignals`); customers get the report without them."""

import logging

from fastapi import APIRouter
from pydantic import ValidationError

from parcelproof.api.deps import Conn, CurrentUser, load_case, load_order, load_product, require
from parcelproof.core import authz, db, storage
from parcelproof.core.models import CaseOut, CatalogItem, Report, StoredClaim

log = logging.getLogger("parcelproof.api")

HOST_WAITING = "model_host_unavailable"  # jobs.last_error prefix set by the worker

router = APIRouter(prefix="/api/cases", tags=["cases"])


@router.get("/{case_id}", response_model=CaseOut)
def get_case(case_id: str, conn: Conn, user: CurrentUser) -> CaseOut:
    case = load_case(conn, case_id)
    require(conn, user, "ViewCase", ("Case", case_id), [authz.case_entity(case)], case_id=case_id)
    product = load_product(conn, load_order(conn, case["order_id"])["product_id"])
    job = db.row(conn, "SELECT status, last_error FROM jobs WHERE case_id=? ORDER BY created_at DESC LIMIT 1",
                 (case_id,))
    waiting = bool(job and job["status"] == "queued" and (job["last_error"] or "").startswith(HOST_WAITING))
    report = None
    if case["report_path"]:
        try:
            report = Report.model_validate_json(storage.from_data(case["report_path"]).read_bytes())
        except (OSError, ValidationError):
            log.exception("report unreadable", extra={"case_id": case_id, "event": "report_unreadable"})
        if report is not None:
            risk = authz.authorize(("User", user["user_id"]), "ViewRiskSignals", ("Case", case_id),
                                   [authz.user_entity(user), authz.case_entity(case)])
            if not risk.allowed:
                report = report.model_copy(update={"risk_signals": []})
    return CaseOut(
        case_id=case_id, order_id=case["order_id"], title=product["title"], status=case["status"],
        created_at=case["created_at"], items=[CatalogItem(**i) for i in product["items"]],
        claim=StoredClaim(**db.loads(case["claim_json"])),
        evidence_strength=case["evidence_strength"], notice_draft=case["notice_draft"],
        notice_sent_at=case["notice_sent_at"], waiting_for_model_host=waiting, report=report,
    )
