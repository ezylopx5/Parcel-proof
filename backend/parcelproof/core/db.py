"""SQLite access (stdlib sqlite3, WAL). One short-lived connection per request or job step."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from parcelproof.core.config import settings
from parcelproof.core.crypto import sha256_hex
from parcelproof.core.timeutil import now_iso

SCHEMA = Path(__file__).with_name("schema.sql")
AUDIT_GENESIS = "0" * 64


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=15000")
    return conn


# Additive migrations for databases created by an older schema.sql: (table, column, definition).
_ADDED_COLUMNS = [("ledger", "step", "TEXT")]


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA.read_text())
    for table, column, definition in _ADDED_COLUMNS:
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in have:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE ... COMMIT, rolling back on any exception."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


@contextmanager
def session_scope(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def row(conn: sqlite3.Connection, sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r is not None else None


def rows(conn: sqlite3.Connection, sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def loads(value: str | None, default: Any = None) -> Any:
    return json.loads(value) if value else default


def dumps(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


# ---------------------------------------------------------------- audit log


def audit(conn: sqlite3.Connection, actor: str, event: str, details: dict, case_id: str | None = None) -> str:
    """Appends a hash-chained audit row. Call inside the caller's transaction when there is one.

    Reading the last hash and inserting the new row must be one atomic step, or two writers at the same moment
    both chain onto the same row and fork the chain. Outside a transaction this takes the write lock itself;
    inside one, the caller's BEGIN IMMEDIATE already holds it."""
    if not conn.in_transaction:
        with transaction(conn):
            return _append_audit(conn, actor, event, details, case_id)
    return _append_audit(conn, actor, event, details, case_id)


def _append_audit(conn: sqlite3.Connection, actor: str, event: str, details: dict, case_id: str | None) -> str:
    prev = conn.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = prev["hash"] if prev else AUDIT_GENESIS
    ts = now_iso()
    details_json = dumps(details)
    digest = sha256_hex(f"{prev_hash}|{case_id or ''}|{ts}|{actor}|{event}|{details_json}".encode())
    conn.execute(
        "INSERT INTO audit (case_id, ts, actor, event, details_json, prev_hash, hash) VALUES (?,?,?,?,?,?,?)",
        (case_id, ts, actor, event, details_json, prev_hash, digest),
    )
    return digest


def verify_audit_chain(conn: sqlite3.Connection) -> tuple[bool, int | None]:
    """Recomputes the whole chain. Returns (ok, first_bad_id)."""
    prev_hash = AUDIT_GENESIS
    for r in conn.execute("SELECT * FROM audit ORDER BY id"):
        expected = sha256_hex(
            f"{prev_hash}|{r['case_id'] or ''}|{r['ts']}|{r['actor']}|{r['event']}|{r['details_json']}".encode()
        )
        if r["prev_hash"] != prev_hash or r["hash"] != expected:
            return False, r["id"]
        prev_hash = r["hash"]
    return True, None
