"""Everything one pipeline run needs about a case, loaded once from the database."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from parcelproof.core import db, storage
from parcelproof.core.config import PipelineConfig, load_pipeline_config


@dataclass
class SessionData:
    row: dict[str, Any]
    chunks: list[dict[str, Any]]  # ledger rows, by seq
    events: list[dict[str, Any]]  # session_events, by event_id

    @property
    def session_id(self) -> str:
        return self.row["session_id"]

    @property
    def videos(self) -> list[dict[str, Any]]:
        return [c for c in self.chunks if c["kind"] == "video"]

    @property
    def stills(self) -> list[dict[str, Any]]:
        return [c for c in self.chunks if c["kind"] == "still"]

    @property
    def derived_dir(self) -> Path:
        return storage.derived_session_dir(self.session_id)


@dataclass
class CaseContext:
    case: dict[str, Any]
    order: dict[str, Any]
    product: dict[str, Any]
    items: list[dict[str, Any]]
    sessions: list[SessionData]
    cfg: PipelineConfig
    out_override: Path | None = None  # the golden runner writes here, never over a signed case's files

    @property
    def case_id(self) -> str:
        return self.case["case_id"]

    @property
    def main(self) -> SessionData:
        """The unboxing session the claim was made on (follow-up clips come later in the list)."""
        return self.sessions[0]

    @property
    def out_dir(self) -> Path:
        return self.out_override or storage.derived_case_dir(self.case_id)

    def write_json(self, name: str, obj: Any) -> Path:
        return write_json(self.out_dir / name, obj)


def write_json(path: Path, obj: Any) -> Path:
    """Atomic write (temp file + rename), so a crash never leaves half a file for the next run to trust."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False))
    os.replace(tmp, path)
    return path


def read_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def load_session(conn: sqlite3.Connection, session_id: str) -> SessionData:
    row = db.row(conn, "SELECT * FROM sessions WHERE session_id=?", (session_id,))
    if not row:
        raise LookupError(f"session {session_id} not found")
    chunks = db.rows(conn, "SELECT * FROM ledger WHERE session_id=? ORDER BY seq", (session_id,))
    events = db.rows(conn, "SELECT * FROM session_events WHERE session_id=? ORDER BY event_id", (session_id,))
    return SessionData(row, chunks, events)


def load_context(conn: sqlite3.Connection, case_id: str, cfg: PipelineConfig | None = None) -> CaseContext:
    case = db.row(conn, "SELECT * FROM cases WHERE case_id=?", (case_id,))
    if not case:
        raise LookupError(f"case {case_id} not found")
    order = db.row(conn, "SELECT * FROM orders WHERE order_id=?", (case["order_id"],))
    product = db.row(conn, "SELECT * FROM products WHERE product_id=?", (order["product_id"],))
    items = db.loads(product["items_json"], [])
    sessions = [load_session(conn, sid) for sid in db.loads(case["session_ids_json"], [])]
    if not sessions:
        raise LookupError(f"case {case_id} has no sessions")
    return CaseContext(case, order, product, items, sessions, cfg or load_pipeline_config())
