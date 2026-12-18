"""Retention (AGENTS.md section 7, privacy): evidence is deleted 30 days after the case was opened, and a
capture session that was never finished is deleted after a day. Used by scripts/cleanup.py.

Deletion removes the case's and its sessions' files (evidence and derived) and their database rows. The
audit log is append-only by design: each deletion adds a row saying what was removed and why, and older
audit rows stay (they hold IDs and decisions, no media). A deleted case's Verify page then says "not found".
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import stat
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from parcelproof.core import db, storage
from parcelproof.core.timeutil import iso, utcnow

ACTOR = "System::retention"


@dataclass
class Plan:
    cases: list[str] = field(default_factory=list)
    case_sessions: dict[str, list[str]] = field(default_factory=dict)
    orphan_sessions: list[str] = field(default_factory=list)

    def paths(self) -> list[Path]:
        out = []
        for cid in self.cases:
            out += [storage.case_dir(cid), storage.derived_case_dir(cid)]
            for sid in self.case_sessions[cid]:
                out += [storage.session_dir(sid), storage.derived_session_dir(sid)]
        for sid in self.orphan_sessions:
            out += [storage.session_dir(sid), storage.derived_session_dir(sid)]
        return [p for p in out if p.exists()]


def plan(conn: sqlite3.Connection, days: int = 30, orphan_hours: int = 24) -> Plan:
    now = utcnow()
    p = Plan()
    for c in db.rows(conn, "SELECT case_id, session_ids_json FROM cases WHERE created_at < ? ORDER BY created_at",
                     (iso(now - timedelta(days=days)),)):
        p.cases.append(c["case_id"])
        p.case_sessions[c["case_id"]] = db.loads(c["session_ids_json"], [])
    p.orphan_sessions = [s["session_id"] for s in db.rows(
        conn, "SELECT session_id FROM sessions WHERE status='open' AND case_id IS NULL AND started_at < ?",
        (iso(now - timedelta(hours=orphan_hours)),))]
    return p


def _rmtree(path: Path) -> None:
    def retry(func, target, _exc):  # write-once files are read-only; make them writable, then delete
        os.chmod(target, stat.S_IWUSR | stat.S_IRUSR)
        func(target)
    shutil.rmtree(path, onexc=retry)


def _delete_sessions(conn: sqlite3.Connection, session_ids: list[str]) -> None:
    for sid in session_ids:
        conn.execute("DELETE FROM ledger WHERE session_id=?", (sid,))
        conn.execute("DELETE FROM session_events WHERE session_id=?", (sid,))
        conn.execute("DELETE FROM sessions WHERE session_id=?", (sid,))


def apply(conn: sqlite3.Connection, p: Plan, days: int, orphan_hours: int) -> dict[str, int]:
    """Deletes what `plan` found: database rows in one transaction with the audit rows, then the files."""
    paths = p.paths()
    with db.transaction(conn):
        for cid in p.cases:
            sids = p.case_sessions[cid]
            _delete_sessions(conn, sids)
            for table in ("jobs", "notifications", "agent_runs"):
                conn.execute(f"DELETE FROM {table} WHERE case_id=?", (cid,))
            conn.execute("DELETE FROM cases WHERE case_id=?", (cid,))
            db.audit(conn, ACTOR, "retention_deleted", {"older_than_days": days, "sessions": sids}, case_id=cid)
        _delete_sessions(conn, p.orphan_sessions)
        for sid in p.orphan_sessions:
            db.audit(conn, ACTOR, "orphan_session_deleted", {"older_than_hours": orphan_hours, "session_id": sid})
    for path in paths:
        _rmtree(path)
    return {"cases": len(p.cases), "orphan_sessions": len(p.orphan_sessions), "folders": len(paths)}
