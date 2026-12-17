"""Cases. M1 returns the locked claim and status; the report, media and decisions arrive in M3-M4."""

from fastapi import APIRouter

from parcelproof.api.deps import Conn, CurrentUser, load_case, load_order, load_product, require
from parcelproof.core import authz, db
from parcelproof.core.models import CaseOut, CatalogItem, StoredClaim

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
    return CaseOut(
        case_id=case_id, order_id=case["order_id"], title=product["title"], status=case["status"],
        created_at=case["created_at"], items=[CatalogItem(**i) for i in product["items"]],
        claim=StoredClaim(**db.loads(case["claim_json"])),
        evidence_strength=case["evidence_strength"], notice_draft=case["notice_draft"],
        notice_sent_at=case["notice_sent_at"], waiting_for_model_host=waiting,
    )
