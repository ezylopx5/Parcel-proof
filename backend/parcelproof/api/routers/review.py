"""The seller's reviewer: the queue, the decision, the access and agent trace, and Q&A with the assistant.

A person decides (ADR-008): the decision needs Cedar `Decide`, which the agent is forbidden, and a written
reason. Once saved, a database trigger keeps it from changing.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter

from parcelproof.agent.run import ask_case
from parcelproof.api.deps import Conn, CurrentUser, load_case, require
from parcelproof.api.errors import ApiError
from parcelproof.core import authz, db
from parcelproof.core.models import (
    AgentRunOut,
    AgentToolCall,
    AskRequest,
    AskResponse,
    AuditEntry,
    CaseDecision,
    DecisionRequest,
    ReviewCaseSummary,
    TraceOut,
)
from parcelproof.core.notify import notify
from parcelproof.core.timeutil import iso, now_iso, utcnow

router = APIRouter(prefix="/api", tags=["review"])

DECISION_TEXT = {
    "replace": "The seller will send a replacement",
    "refund": "The seller will refund you",
    "more_info": "The seller asked for more information",
    "decline": "The seller declined the claim",
}


@router.get("/review/cases", response_model=list[ReviewCaseSummary])
def review_queue(conn: Conn, user: CurrentUser) -> list[ReviewCaseSummary]:
    require(conn, user, "ReviewQueue", ("App", "parcelproof"), [authz.app_entity()])
    found = db.rows(
        conn,
        "SELECT c.*, p.title, u.display_name AS customer_name,"
        " (SELECT COUNT(*) FROM cases c2 WHERE c2.customer_id=c.customer_id"
        "   AND c2.created_at >= ?) AS claims_30d"
        " FROM cases c JOIN orders o ON o.order_id=c.order_id JOIN products p ON p.product_id=o.product_id"
        " JOIN users u ON u.user_id=c.customer_id WHERE c.seller_id=?"
        " ORDER BY (c.decision_json IS NULL) DESC, (c.notice_sent_at IS NOT NULL) DESC, c.created_at DESC LIMIT 200",
        (iso(utcnow() - timedelta(days=30)), user.get("seller_id") or ""),
    )
    out = []
    for c in found:
        claim = db.loads(c["claim_json"], {})
        decision = db.loads(c["decision_json"])
        out.append(ReviewCaseSummary(
            case_id=c["case_id"], order_id=c["order_id"], title=c["title"], customer_name=c["customer_name"],
            status=c["status"], created_at=c["created_at"], claim_all_good=claim.get("all_good", False),
            claim_types=sorted({i["type"] for i in claim.get("items", [])}),
            evidence_strength=c["evidence_strength"], notice_sent_at=c["notice_sent_at"],
            decision=decision["action"] if decision else None, claims_30d=c["claims_30d"],
        ))
    return out


@router.post("/cases/{case_id}/decision", response_model=CaseDecision)
def decide(case_id: str, body: DecisionRequest, conn: Conn, user: CurrentUser) -> CaseDecision:
    case = load_case(conn, case_id)
    require(conn, user, "Decide", ("Case", case_id), [authz.case_entity(case)], case_id=case_id)
    if case["status"] != "ready":
        raise ApiError(409, "not_ready", "decide once the evidence report is ready")
    if case["decision_json"]:
        raise ApiError(409, "already_decided", "this case already has a decision")
    decision = CaseDecision(action=body.action, reason=body.reason.strip(), by=user["display_name"], at=now_iso())
    with db.transaction(conn):
        updated = conn.execute("UPDATE cases SET decision_json=?, updated_at=? WHERE case_id=? AND decision_json IS NULL",
                               (db.dumps(decision.model_dump()), decision.at, case_id)).rowcount
        if not updated:
            raise ApiError(409, "already_decided", "this case already has a decision")
        db.audit(conn, f"User::{user['user_id']}", "decision", {"action": body.action, "reason": decision.reason},
                 case_id=case_id)
        notify(conn, case["customer_id"], "decision",
               f"Order {case['order_id']}: {DECISION_TEXT[body.action]}. Reason: {decision.reason[:200]}", case_id)
    return decision


@router.get("/cases/{case_id}/trace", response_model=TraceOut)
def trace(case_id: str, conn: Conn, user: CurrentUser) -> TraceOut:
    """Who and what touched this case: Cedar decisions, the pipeline, the agent's tool calls and denials."""
    case = load_case(conn, case_id)
    require(conn, user, "ViewRiskSignals", ("Case", case_id), [authz.case_entity(case)], case_id=case_id)
    chain = db.audit_chain_status(conn, case_id)
    rows = db.rows(conn, "SELECT * FROM audit WHERE case_id=? ORDER BY id DESC LIMIT 200", (case_id,))
    user_ids = sorted({a["actor"].removeprefix("User::") for a in rows if a["actor"].startswith("User::")})
    names = {u["user_id"]: u["display_name"] for u in db.rows(
        conn, f"SELECT user_id, display_name FROM users WHERE user_id IN ({','.join('?' * len(user_ids))})", tuple(user_ids))}
    audit = [AuditEntry(ts=a["ts"], actor=a["actor"], event=a["event"], details=db.loads(a["details_json"], {}),
                        actor_label=names.get(a["actor"].removeprefix("User::")) if a["actor"].startswith("User::") else None)
             for a in rows]
    runs = [AgentRunOut(run_id=r["run_id"], kind=r["kind"], model_id=r["model_id"], accepted=bool(r["accepted"]),
                        fallback_reason=r["fallback_reason"], duration_ms=r["duration_ms"], created_at=r["created_at"],
                        tool_calls=[AgentToolCall(**{k: t.get(k) for k in AgentToolCall.model_fields if k in t})
                                    for t in db.loads(r["tool_calls_json"], [])])
            for r in db.rows(conn, "SELECT * FROM agent_runs WHERE case_id=? ORDER BY created_at DESC LIMIT 20",
                             (case_id,))]
    return TraceOut(audit_chain_ok=chain.log_ok, case_chain_ok=chain.case_ok, off_chain=chain.off_chain,
                    audit=audit, agent_runs=runs)


@router.post("/cases/{case_id}/ask", response_model=AskResponse)
def ask(case_id: str, body: AskRequest, conn: Conn, user: CurrentUser) -> AskResponse:
    """Reviewer Q&A with the evidence assistant (P1). Same tools, same Cedar checks, same guard."""
    case = load_case(conn, case_id)
    require(conn, user, "AskAgent", ("Case", case_id), [authz.case_entity(case)], case_id=case_id)
    if not case["report_path"]:
        raise ApiError(409, "not_ready", "the evidence report isn't ready yet")
    return AskResponse(**ask_case(conn, case_id, body.question))
