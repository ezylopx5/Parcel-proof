"""Cases. M1 returns the locked claim and status; the report, media and decisions arrive in M3-M4."""

from fastapi import APIRouter

from parcelproof.api.deps import Conn, CurrentUser, load_case, require
from parcelproof.core import authz, db
from parcelproof.core.models import CaseOut, StoredClaim

router = APIRouter(prefix="/api/cases", tags=["cases"])


@router.get("/{case_id}", response_model=CaseOut)
def get_case(case_id: str, conn: Conn, user: CurrentUser) -> CaseOut:
    case = load_case(conn, case_id)
    require(conn, user, "ViewCase", ("Case", case_id), [authz.case_entity(case)], case_id=case_id)
    title = db.row(
        conn, "SELECT p.title FROM orders o JOIN products p ON p.product_id=o.product_id WHERE o.order_id=?",
        (case["order_id"],),
    )["title"]
    return CaseOut(
        case_id=case_id, order_id=case["order_id"], title=title, status=case["status"],
        created_at=case["created_at"], claim=StoredClaim(**db.loads(case["claim_json"])),
        evidence_strength=case["evidence_strength"], notice_draft=case["notice_draft"],
        notice_sent_at=case["notice_sent_at"],
    )
