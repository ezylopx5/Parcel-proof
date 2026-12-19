"""The analysis worker: claims one job at a time from the SQLite `jobs` table and runs the pipeline.

- A claim is a lease: a job left `running` for longer than LEASE_S (the worker died) is claimed again.
- At most MAX_ATTEMPTS real failures, with growing back-off, then the job and case are marked failed.
- When the model host is down or still warming up, the job goes back to the queue for HOST_WAIT_S
  without using up an attempt, and the case page says it's waiting for the model host.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from datetime import timedelta
from typing import Any

from parcelproof.agent.run import explain_case
from parcelproof.core import cloud_archive, db
from parcelproof.core.notify import notify
from parcelproof.core.timeutil import iso, utcnow
from parcelproof.pipeline.run import run_case
from parcelproof.providers import Detector, ModelHostUnavailable

LEASE_S = 15 * 60
MAX_ATTEMPTS = 3
HOST_WAIT_S = 30
RETRY_BASE_S = 30
WORKER = "Worker::analysis"
HOST_WAITING = "model_host_unavailable"

log = logging.getLogger("parcelproof.worker")


def claim_job(conn: sqlite3.Connection) -> dict[str, Any] | None:
    now = utcnow()
    now_s, stale = iso(now), iso(now - timedelta(seconds=LEASE_S))
    with db.transaction(conn):
        job = db.row(
            conn,
            "SELECT * FROM jobs WHERE (status='queued' AND (not_before IS NULL OR not_before <= ?))"
            " OR (status='running' AND locked_at < ?) ORDER BY created_at LIMIT 1",
            (now_s, stale),
        )
        if not job:
            return None
        conn.execute(
            "UPDATE jobs SET status='running', locked_at=?, attempts=attempts+1, updated_at=? WHERE job_id=?",
            (now_s, now_s, job["job_id"]),
        )
        conn.execute(
            "UPDATE cases SET status='analyzing', updated_at=? WHERE case_id=? AND status IN ('queued', 'analyzing')",
            (now_s, job["case_id"]),
        )
        case = db.row(conn, "SELECT session_ids_json FROM cases WHERE case_id=?", (job["case_id"],))
        for sid in db.loads(case["session_ids_json"], []):
            conn.execute("UPDATE sessions SET status='analyzing' WHERE session_id=? AND status='finalized'", (sid,))
    return db.row(conn, "SELECT * FROM jobs WHERE job_id=?", (job["job_id"],))


def _set_sessions(conn: sqlite3.Connection, case_id: str, status: str) -> None:
    case = db.row(conn, "SELECT session_ids_json FROM cases WHERE case_id=?", (case_id,))
    for sid in db.loads(case["session_ids_json"], []):
        conn.execute("UPDATE sessions SET status=? WHERE session_id=? AND status='analyzing'", (status, sid))


def process_job(conn: sqlite3.Connection, job: dict[str, Any], detector: Detector | None = None,
                agent: str | None = None) -> str:
    """Runs one claimed job. Returns 'done', 'waiting' (model host), 'retry' or 'failed'."""
    case_id, job_id = job["case_id"], job["job_id"]
    extra = {"case_id": case_id, "job_id": job_id}
    log.info("analysis started (attempt %s)", job["attempts"], extra={**extra, "event": "job_started"})
    t0 = time.perf_counter()
    try:
        summary = run_case(conn, case_id, detector)
    except ModelHostUnavailable as exc:
        later = iso(utcnow() + timedelta(seconds=HOST_WAIT_S))
        with db.transaction(conn):
            conn.execute(
                "UPDATE jobs SET status='queued', attempts=attempts-1, locked_at=NULL, not_before=?,"
                " last_error=?, updated_at=? WHERE job_id=?",
                (later, f"{HOST_WAITING}: {exc}"[:500], iso(utcnow()), job_id),
            )
        log.warning("model host unavailable, retrying in %ss: %s", HOST_WAIT_S, exc,
                    extra={**extra, "event": "job_waiting_for_host"})
        return "waiting"
    except Exception as exc:  # any stage failure is recorded and retried
        error = f"{type(exc).__name__}: {exc}"[:500]
        now = utcnow()
        final = job["attempts"] >= MAX_ATTEMPTS
        with db.transaction(conn):
            if final:
                conn.execute("UPDATE jobs SET status='failed', last_error=?, updated_at=? WHERE job_id=?",
                             (error, iso(now), job_id))
                conn.execute("UPDATE cases SET status='failed', updated_at=? WHERE case_id=?", (iso(now), case_id))
                _set_sessions(conn, case_id, "failed")
                db.audit(conn, WORKER, "analysis_failed", {"job_id": job_id, "error": error}, case_id=case_id)
            else:
                later = iso(now + timedelta(seconds=RETRY_BASE_S * job["attempts"]))
                conn.execute(
                    "UPDATE jobs SET status='queued', locked_at=NULL, not_before=?, last_error=?, updated_at=?"
                    " WHERE job_id=?",
                    (later, error, iso(now), job_id),
                )
        log.exception("analysis %s", "failed" if final else "will retry", extra={**extra, "event": "job_error"})
        return "failed" if final else "retry"

    # The evidence assistant explains the signed report (M4). It never raises and never blocks the case:
    # if the model host is down or the output fails the guard, the templates write the explanation.
    pending = db.row(conn, "SELECT 1 FROM cases WHERE case_id=? AND report_path IS NOT NULL AND agent_output_json IS NULL",
                     (case_id,))
    if pending:
        outcome = explain_case(conn, case_id, mode=agent)
        if outcome is not None:
            log.info("explanation written by %s", outcome.source,
                     extra={**extra, "event": "agent_done", "duration_ms": outcome.duration_ms})

    # A locked copy of the signed manifest goes to Amazon S3 when a bucket is configured. Never blocks the case.
    if db.row(conn, "SELECT 1 FROM cases WHERE case_id=? AND signature_b64 IS NOT NULL", (case_id,)):
        cloud_archive.archive_if_enabled(conn, case_id, actor=WORKER)

    now = iso(utcnow())
    with db.transaction(conn):
        conn.execute("UPDATE jobs SET status='done', last_error=NULL, updated_at=? WHERE job_id=?", (now, job_id))
        case = db.row(conn, "SELECT report_path, customer_id, order_id FROM cases WHERE case_id=?", (case_id,))
        if case and case["report_path"]:  # the signed report exists (M3): the case is ready
            conn.execute("UPDATE cases SET status='ready', updated_at=? WHERE case_id=?", (now, case_id))
            _set_sessions(conn, case_id, "done")
            notify(conn, case["customer_id"], "report_ready",
                   f"Your evidence report for order {case['order_id']} is ready.", case_id, once=True)
        db.audit(conn, WORKER, "analysis_done",
                 {"job_id": job_id, "stages_ms": summary["stages_ms"], "coverage_full": summary["coverage"]["full"]},
                 case_id=case_id)
    log.info("analysis done", extra={**extra, "event": "job_done",
                                     "duration_ms": round((time.perf_counter() - t0) * 1000)})
    return "done"


def run_forever(poll_s: float = 2.0, once: bool = False) -> None:
    with db.session_scope() as conn:
        db.init_db(conn)
        log.info("worker ready", extra={"event": "worker_ready"})
        while True:
            job = claim_job(conn)
            if job:
                process_job(conn, job)
                continue
            if once:
                return
            time.sleep(poll_s)
