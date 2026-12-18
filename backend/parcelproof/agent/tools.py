"""The evidence assistant's tools. Each call asks Cedar first (principal Agent::"evidence-assistant"), counts
against the tool-call limit and is recorded for the trace panel and the audit log.

The tools read an in-memory snapshot of the signed report, never the database: Strands may run tools on
other threads, and the agent must only ever see what was signed. The two write-like tools only keep a draft
or a suggestion in memory; the caller saves them after the output passes the guard.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from strands import tool

from parcelproof.core import authz

AGENT = ("Agent", authz.AGENT_ID)
STEP_NAMES = {"label": "label", "sealed": "sealed box", "open": "opening", "unpack": "unpacking",
              "flatlay": "flat-lay", "empty_box": "empty box"}


@dataclass
class Snapshot:
    case: dict[str, Any]  # the cases row (for Cedar: customer, seller_id)
    title: str
    report: dict[str, Any]
    verify_url: str

    @property
    def case_id(self) -> str:
        return self.case["case_id"]


@dataclass
class Toolbox:
    snap: Snapshot
    max_calls: int = 6
    trace: list[dict[str, Any]] = field(default_factory=list)
    notice: str | None = None
    followups: list[dict[str, Any]] = field(default_factory=list)
    _calls: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    # ------------------------------------------------------------ plumbing

    def authorize(self, action: str) -> authz.Decision:
        return authz.authorize(AGENT, action, ("Case", self.snap.case_id),
                               [authz.agent_entity(), authz.case_entity(self.snap.case)])

    def record(self, kind: str, name: str, action: str, args: dict, decision: authz.Decision | None,
               outcome: str, ms: int = 0) -> None:
        with self._lock:
            self.trace.append({
                "kind": kind, "tool": name, "action": action, "input": args,
                "decision": "allow" if decision and decision.allowed else "deny",
                "policy_ids": decision.policy_ids if decision else [], "outcome": outcome, "ms": ms,
            })

    def permission_checks(self) -> None:
        """Before each run, ask Cedar about the actions the agent must never take, so the trace and the audit
        log show the forbid policy at work (the agent has no tools for these either)."""
        for action in ("Decide", "SendNotice", "SetItemStatus"):
            self.record("permission_check", "-", action, {}, self.authorize(action), "checked")

    def call(self, name: str, action: str, case_id: str, args: dict, fn) -> str:
        t0 = time.perf_counter()
        with self._lock:
            self._calls += 1
            n = self._calls
        if n > self.max_calls:
            self.record("tool", name, action, args, None, "limit_reached")
            return json.dumps({"error": "Tool call limit reached. Answer now with what you have."})
        if case_id != self.snap.case_id:
            self.record("tool", name, action, args, None, "wrong_case")
            return json.dumps({"error": f"This run can only read case {self.snap.case_id}."})
        decision = self.authorize(action)
        if not decision.allowed:
            self.record("tool", name, action, args, decision, "denied")
            return json.dumps({"error": f"{action} is not allowed for the evidence assistant."})
        result = fn()
        self.record("tool", name, action, args, decision, "ok", round((time.perf_counter() - t0) * 1000))
        return json.dumps(result, ensure_ascii=False)

    # ------------------------------------------------------------ data views (what each tool returns)

    def case_view(self) -> dict[str, Any]:
        r = self.snap.report
        names = {i["item_id"]: i["name"] for i in r["items"]}
        claim = r["claim"]
        return {
            "case_id": self.snap.case_id, "order_id": r["order_id"], "product": self.snap.title,
            "claim": {
                "all_good": claim["all_good"],
                "items": [{"item_id": c["item_id"], "name": names.get(c["item_id"], c["item_id"]), "type": c["type"]}
                          for c in claim.get("items") or []],
                "note": f"<customer_note>{claim['note']}</customer_note>" if claim.get("note") else None,
            },
            "items": [{"item_id": i["item_id"], "name": i["name"], "expected_qty": i["expected_qty"],
                       "status": i["status"], "qty_seen": i["qty_seen"], "explanation": i["explanation"]}
                      for i in r["items"]],
            "claim_outcomes": [{"item_id": o["item_id"], "type": o["type"], "outcome": o["outcome"],
                                "explanation": o["explanation"]} for o in r.get("claim_outcomes", [])],
            "main_product_check": ({k: r["main_product"][k] for k in ("item_id", "status", "explanation", "product_seen")}
                                   if r.get("main_product") else None),
            "evidence_strength": r["evidence_strength"],
            "evidence_quality": r["quality"],
            "verification_link": self.snap.verify_url,
        }

    def item_view(self, item_id: str) -> dict[str, Any]:
        item = next((i for i in self.snap.report["items"] if i["item_id"] == item_id), None)
        if item is None:
            return {"error": f"no item {item_id!r} on this order"}
        return {
            "item_id": item_id, "name": item["name"], "status": item["status"], "explanation": item["explanation"],
            "flatlay_check": item.get("flatlay_verifier"),
            "checked_views": [{"step": STEP_NAMES.get(e.get("step") or "", e.get("step")), "time_s": e.get("t"),
                               "answer": e["verifier"], "model_saw": e.get("object_seen", ""),
                               "detector_score": e["det_score"]} for e in item.get("evidence", [])],
        }

    def coverage_view(self) -> dict[str, Any]:
        cov = self.snap.report["coverage"]
        return {"full_coverage": cov["full"],
                "steps": [{"step": STEP_NAMES.get(s["step"], s["step"]), "recorded": s["recorded"],
                           "skipped": s["skipped"], "passed": s["passed"], "problem": s.get("reason")}
                          for s in cov["steps"]]}

    def integrity_view(self) -> dict[str, Any]:
        r = self.snap.report
        return {"parcel_label": r["binding"], "evidence_strength": r["evidence_strength"],
                "weaknesses": r.get("weaknesses", []), "integrity": {k: v for k, v in r["integrity"].items()
                                                                     if k != "chain_heads"},
                "reviewer_only_signals": r.get("risk_signals", [])}

    # ------------------------------------------------------------ the Strands tools

    def tools(self) -> list:
        box = self

        @tool
        def get_case(case_id: str) -> str:
            """The order, the customer's locked claim, every item's status and the claim outcomes. Call first."""
            return box.call("get_case", "ReadCase", case_id, {"case_id": case_id}, box.case_view)

        @tool
        def get_item_evidence(case_id: str, item_id: str) -> str:
            """For one item: the views the verifier checked (step, time in seconds, answer, what it saw) and the
            flat-lay check."""
            return box.call("get_item_evidence", "ReadItemEvidence", case_id, {"case_id": case_id, "item_id": item_id},
                            lambda: box.item_view(item_id))

        @tool
        def get_coverage(case_id: str) -> str:
            """Which guided steps were recorded, skipped or too unclear."""
            return box.call("get_coverage", "ReadCoverage", case_id, {"case_id": case_id}, box.coverage_view)

        @tool
        def get_integrity(case_id: str) -> str:
            """Parcel label binding, evidence strength, its weaknesses and the recording's integrity signals."""
            return box.call("get_integrity", "ReadIntegrity", case_id, {"case_id": case_id}, box.integrity_view)

        @tool
        def draft_seller_notice(case_id: str, text: str) -> str:
            """Save a draft message to the seller. Nothing is sent: the customer reviews it and taps Send."""
            def save() -> dict:
                box.notice = text.strip()[:1500]
                return {"saved": True, "sent": False}
            return box.call("draft_seller_notice", "DraftNotice", case_id, {"case_id": case_id, "chars": len(text)}, save)

        @tool
        def suggest_followup_capture(case_id: str, item_ids: list[str], reason: str) -> str:
            """Suggest an optional short clip for items the recording couldn't settle. Never required."""
            def save() -> dict:
                box.followups.append({"item_ids": item_ids[:5], "reason": reason.strip()[:200]})
                return {"suggested": True}
            return box.call("suggest_followup_capture", "SuggestFollowup", case_id,
                            {"case_id": case_id, "item_ids": item_ids}, save)

        return [get_case, get_item_evidence, get_coverage, get_integrity, draft_seller_notice, suggest_followup_capture]
