"""Runs the evidence assistant on a signed case (AGENTS.md section 9, ADR-008).

explain_case never raises and never blocks a case: if the model host is down, the run times out, the output
fails the guard twice, or AGENT=template, the deterministic templates write the explanation instead. Every run
is stored in agent_runs with its tool trace, and every Cedar decision the agent got goes to the audit log.
The agent only explains the signed report; it can't change a status, decide or send anything.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from parcelproof.agent import guard, prompts, templates
from parcelproof.agent.tools import Snapshot, Toolbox
from parcelproof.core import db, storage
from parcelproof.core.config import load_pipeline_config, settings
from parcelproof.core.ids import new_ulid
from parcelproof.core.timeutil import now_iso

log = logging.getLogger("parcelproof.agent")
ACTOR = "agent:evidence-assistant"


@dataclass
class RunOutcome:
    run_id: str
    source: str  # "agent" or "template"
    output: dict[str, Any]
    notice: str | None
    fallback_reason: str | None = None
    trace: list[dict[str, Any]] = field(default_factory=list)
    duration_ms: int = 0


def agent_config() -> dict[str, Any]:
    cfg = {"model_id": "qwen3-vl:8b-instruct", "temperature": 0.2, "max_tokens": 1500, "num_ctx": 16384,
           "max_tool_calls": 6, "timeout_s": 60}
    cfg.update(load_pipeline_config().section("agent"))
    return cfg


def load_snapshot(conn, case_id: str) -> Snapshot:
    case = db.row(conn, "SELECT * FROM cases WHERE case_id=?", (case_id,))
    if case is None or not case["report_path"]:
        raise LookupError(f"case {case_id} has no signed report")
    report = json.loads(storage.from_data(case["report_path"]).read_bytes())
    order = db.row(conn, "SELECT p.title FROM orders o JOIN products p ON p.product_id=o.product_id WHERE o.order_id=?",
                   (case["order_id"],))
    return Snapshot(case=case, title=order["title"] if order else case["order_id"], report=report,
                    verify_url=f"{settings().public_url}/verify/{case_id}")


def make_model(cfg: dict[str, Any]):
    from strands.models.ollama import OllamaModel

    s = settings()
    if not s.model_host_url or not s.model_host_token:
        raise RuntimeError("model host not configured")
    return OllamaModel(
        s.model_host_url,
        ollama_client_args={"headers": {"Authorization": f"Bearer {s.model_host_token}"}, "timeout": cfg["timeout_s"]},
        model_id=cfg["model_id"], temperature=cfg["temperature"], max_tokens=cfg["max_tokens"],
        options={"num_ctx": cfg["num_ctx"]}, keep_alive="60m",
    )


def _invoke(box: Toolbox, task: str, schema: type[BaseModel], cfg: dict[str, Any], model=None) -> BaseModel:
    """One Strands run in a worker thread, cut off after timeout_s (the thread is told to stop at its next turn)."""
    from strands import Agent

    cancel = threading.Event()

    def work() -> BaseModel:
        agent = Agent(model=model or make_model(cfg), tools=box.tools(), system_prompt=prompts.SYSTEM_PROMPT,
                      callback_handler=None)
        result = agent(task, structured_output_model=schema, cancel_signal=cancel)
        out = result.structured_output
        if out is None:
            raise ValueError("no structured output")
        return out

    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agent")
    try:
        return pool.submit(work).result(timeout=cfg["timeout_s"] * 2)
    except FutureTimeout as exc:
        cancel.set()
        raise TimeoutError("agent run timed out") from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def describe_error(exc: BaseException) -> str:
    """The error and its root cause (Strands wraps model errors in EventLoopException)."""
    parts, seen = [], set()
    while exc is not None and id(exc) not in seen and len(parts) < 3:
        seen.add(id(exc))
        parts.append(f"{type(exc).__name__}: {str(exc)[:120]}".rstrip(": "))
        exc = exc.__cause__ or exc.__context__
    return " <- ".join(parts)[:300]


def prompt_sha256(task: str) -> str:
    return hashlib.sha256((prompts.SYSTEM_PROMPT + "\n" + task).encode()).hexdigest()


def _template_outcome(snap: Snapshot, run_id: str, reason: str | None, box: Toolbox | None) -> RunOutcome:
    return RunOutcome(run_id, "template", templates.explain(snap.report),
                      templates.seller_notice(snap.report, snap.title, snap.verify_url), reason,
                      box.trace if box else [])


def run_explain(snap: Snapshot, mode: str | None = None, model=None) -> RunOutcome:
    """Pure part of explain_case (no database): agent with guard and one regeneration, else templates."""
    cfg = agent_config()
    run_id = new_ulid()
    mode = mode or settings().agent
    t0 = time.perf_counter()
    if mode != "strands":
        out = _template_outcome(snap, run_id, "agent_disabled", None)
        out.duration_ms = round((time.perf_counter() - t0) * 1000)
        return out
    task = prompts.EXPLAIN_TASK.format(case_id=snap.case_id)
    box = Toolbox(snap, max_calls=cfg["max_tool_calls"])
    box.permission_checks()
    reason = None
    for attempt in range(2):
        box.notice = None
        box.followups.clear()
        box._calls = 0
        try:
            raw = _invoke(box, task, guard.AgentOutput, cfg, model)
        except Exception as exc:  # noqa: BLE001 -- model host down, timeout, invalid JSON: never block the case
            reason = f"agent_error: {describe_error(exc)}"
            log.warning("agent run failed (attempt %d): %s", attempt + 1, reason)
            break
        notice = box.notice
        claimed = bool(snap.report["claim"].get("items"))
        if claimed and not notice:
            notice = templates.seller_notice(snap.report, snap.title, snap.verify_url)
        if notice:
            notice = re.sub(r"\bfootage confirms\b", "footage shows", notice)
        if notice and snap.verify_url not in notice:
            notice = f"{notice.rstrip()}\nSigned evidence report: {snap.verify_url}"
        checked = guard.check_explain(raw, snap.report, notice)
        if checked.ok and checked.output is not None:
            output = dict(checked.output, followups=list(box.followups))
            if len(output["reviewer_brief"]) < 3:  # top up a short brief with the template's grounded bullets
                extra = [b for b in templates.reviewer_brief(snap.report) if b not in output["reviewer_brief"]]
                output["reviewer_brief"] = output["reviewer_brief"] + extra[: 3 - len(output["reviewer_brief"])]
            if checked.dropped_bullets:
                output["dropped_bullets"] = len(checked.dropped_bullets)
            result = RunOutcome(run_id, "agent", output, notice if claimed else None, None, box.trace)
            result.duration_ms = round((time.perf_counter() - t0) * 1000)
            return result
        reason = f"guard: {checked.reason}"
        log.info("agent output rejected (attempt %d): %s", attempt + 1, reason)
        if not (checked.reason or "").startswith("blocked_word"):
            break  # regenerate once only for a blocked word (ADR-008); anything else goes to the template
    out = _template_outcome(snap, run_id, reason, box)
    out.duration_ms = round((time.perf_counter() - t0) * 1000)
    return out


def _store_run(conn, snap: Snapshot, outcome: RunOutcome, kind: str, task: str, model_id: str | None) -> None:
    conn.execute(
        "INSERT INTO agent_runs (run_id, case_id, kind, model_id, prompt_sha256, tool_calls_json, output_json, accepted,"
        " fallback_reason, duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (outcome.run_id, snap.case_id, kind, model_id, prompt_sha256(task), db.dumps(outcome.trace),
         db.dumps(outcome.output), 1 if outcome.source == "agent" else 0, outcome.fallback_reason,
         outcome.duration_ms, now_iso()),
    )
    for t in outcome.trace:
        if t["decision"] == "deny" or t["kind"] == "permission_check" or t["outcome"] != "ok":
            db.audit(conn, ACTOR, "agent_authz", {"run_id": outcome.run_id, "action": t["action"],
                                                  "decision": t["decision"], "policy_ids": t["policy_ids"],
                                                  "outcome": t["outcome"]}, snap.case_id)
    if outcome.trace:
        db.audit(conn, ACTOR, f"agent_{kind}", {"run_id": outcome.run_id, "source": outcome.source,
                                                "tool_calls": sum(1 for t in outcome.trace if t["kind"] == "tool"),
                                                "fallback_reason": outcome.fallback_reason}, snap.case_id)


def explain_case(conn, case_id: str, mode: str | None = None, model=None) -> RunOutcome | None:
    """Explains a signed case and saves the result on it. Never raises; returns None if there is nothing to explain."""
    try:
        snap = load_snapshot(conn, case_id)
    except Exception:
        log.exception("agent: can't load case %s", case_id)
        return None
    try:
        outcome = run_explain(snap, mode, model)
    except Exception as exc:  # belt and braces: the templates can't fail on a valid report
        log.exception("agent: unexpected failure on %s", case_id)
        outcome = _template_outcome(snap, new_ulid(), f"unexpected: {type(exc).__name__}", None)
    task = prompts.EXPLAIN_TASK.format(case_id=case_id)
    stored = dict(outcome.output, source=outcome.source, run_id=outcome.run_id)
    with db.transaction(conn):
        _store_run(conn, snap, outcome, "explain", task, agent_config()["model_id"] if outcome.source == "agent" else None)
        conn.execute("UPDATE cases SET agent_output_json=?, notice_draft=?, updated_at=? WHERE case_id=?",
                     (db.dumps(stored), outcome.notice, now_iso(), case_id))
    return outcome


def ask_case(conn, case_id: str, question: str, mode: str | None = None, model=None) -> dict[str, Any]:
    """Reviewer Q&A (P1). Returns {answer, source, run_id}; falls back to a plain pointer at the report."""
    snap = load_snapshot(conn, case_id)
    cfg = agent_config()
    run_id = new_ulid()
    task = prompts.ASK_TASK.format(case_id=case_id, question=question.replace("<", "(").replace(">", ")")[:500])
    box = Toolbox(snap, max_calls=cfg["max_tool_calls"])
    t0 = time.perf_counter()
    answer, source, reason = None, "template", None
    if (mode or settings().agent) == "strands":
        try:
            raw = _invoke(box, task, guard.AskOutput, cfg, model)
            checked = guard.check_answer(raw, snap.report)
            if checked.ok and checked.output:
                answer, source = checked.output["answer"], "agent"
            else:
                reason = f"guard: {checked.reason}"
        except Exception as exc:  # noqa: BLE001 -- any failure falls back to the template answer
            reason = f"agent_error: {describe_error(exc)}"
    else:
        reason = "agent_disabled"
    if answer is None:
        answer = "The assistant can't answer that right now. " + templates.customer_summary(snap.report)
    outcome = RunOutcome(run_id, source, {"question": question[:500], "answer": answer}, None, reason, box.trace,
                         round((time.perf_counter() - t0) * 1000))
    with db.transaction(conn):
        _store_run(conn, snap, outcome, "ask", task, cfg["model_id"] if source == "agent" else None)
    return {"answer": answer, "source": source, "run_id": run_id}
