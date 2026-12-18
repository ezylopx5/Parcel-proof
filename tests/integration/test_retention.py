"""Retention: cases past 30 days and unfinished sessions past a day are deleted (files and rows) and audited;
a dry run deletes nothing; recent cases are kept."""

import importlib.util
from datetime import timedelta
from pathlib import Path

import pytest
from capture_factory import HAS_FFMPEG, make_capture, seed

from parcelproof.core import db, storage
from parcelproof.core.ids import new_nonce, new_ulid
from parcelproof.core.timeutil import iso, utcnow

pytestmark = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
ROOT = Path(__file__).resolve().parents[2]


def _cleanup():
    spec = importlib.util.spec_from_file_location("cleanup", ROOT / "scripts" / "cleanup.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.main


def test_old_cases_and_orphans_are_deleted_and_audited(tmp_path):
    seed()
    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    old_case, old_sid = make_capture(tmp_path / "old", segments=(4.0,))
    new_case, new_sid = make_capture(tmp_path / "new", segments=(4.0,))
    orphan = new_ulid()
    with db.session_scope() as conn:
        conn.execute("UPDATE cases SET created_at=? WHERE case_id=?", (iso(utcnow() - timedelta(days=31)), old_case))
        order = db.row(conn, "SELECT order_id, customer_id FROM orders WHERE order_id='ORD-1003'")
        conn.execute("INSERT INTO sessions (session_id, order_id, owner_id, mode, nonce, started_at, status)"
                     " VALUES (?,?,?, 'unboxing', ?, ?, 'open')",
                     (orphan, order["order_id"], order["customer_id"], new_nonce(), iso(utcnow() - timedelta(days=2))))
    storage.write_once(storage.chunk_path(orphan, 0, "mp4"), b"partial upload")

    main = _cleanup()
    assert main([]) == 0  # dry run
    assert storage.session_dir(old_sid).exists() and storage.session_dir(orphan).exists()

    assert main(["--apply"]) == 0
    assert not storage.session_dir(old_sid).exists() and not storage.case_dir(old_case).exists()
    assert not storage.derived_session_dir(old_sid).exists() and not storage.session_dir(orphan).exists()
    assert storage.session_dir(new_sid).exists()  # recent evidence stays
    with db.session_scope() as conn:
        assert db.row(conn, "SELECT 1 FROM cases WHERE case_id=?", (old_case,)) is None
        assert db.row(conn, "SELECT 1 FROM ledger WHERE session_id=?", (old_sid,)) is None
        assert db.row(conn, "SELECT 1 FROM sessions WHERE session_id=?", (orphan,)) is None
        assert db.row(conn, "SELECT 1 FROM cases WHERE case_id=?", (new_case,)) is not None
        events = {a["event"] for a in db.rows(conn, "SELECT event FROM audit WHERE actor='System::retention'")}
        assert events == {"retention_deleted", "orphan_session_deleted"} and db.verify_audit_chain(conn)[0]
