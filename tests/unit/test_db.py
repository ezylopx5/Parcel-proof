import hashlib
import sqlite3

import pytest

from parcelproof.core import db


def _seed_case(conn):
    conn.execute("INSERT INTO users VALUES ('U1','a@x','A','customer',NULL,'h','t')")
    conn.execute("INSERT INTO products VALUES ('P1','S','T',NULL,NULL,'[]')")
    conn.execute("INSERT INTO orders VALUES ('O1','U1','S','P1','n','delivered','t')")
    conn.execute(
        "INSERT INTO cases (case_id, order_id, customer_id, seller_id, session_ids_json, claim_json,"
        " claim_stated_at, status, created_at, updated_at) VALUES"
        " ('C1','O1','U1','S','[]','{\"all_good\":true}','2026-12-17T06:00:00.000Z','queued','t','t')"
    )


def test_schema_is_idempotent(conn):
    db.init_db(conn)
    db.init_db(conn)


def test_claim_is_locked(conn):
    _seed_case(conn)
    conn.execute("UPDATE cases SET status='analyzing' WHERE case_id='C1'")  # other fields may change
    with pytest.raises(sqlite3.IntegrityError, match="claim is locked"):
        conn.execute("UPDATE cases SET claim_json='{\"all_good\":false}' WHERE case_id='C1'")
    with pytest.raises(sqlite3.IntegrityError, match="claim is locked"):
        conn.execute("UPDATE cases SET claim_stated_at='2030-01-01' WHERE case_id='C1'")


def test_signature_and_decision_lock(conn):
    _seed_case(conn)
    conn.execute("UPDATE cases SET signature_b64='sig', report_path='r', manifest_path='m' WHERE case_id='C1'")
    with pytest.raises(sqlite3.IntegrityError, match="signed report is locked"):
        conn.execute("UPDATE cases SET signature_b64='other' WHERE case_id='C1'")
    conn.execute("UPDATE cases SET decision_json='{\"action\":\"refund\"}' WHERE case_id='C1'")
    with pytest.raises(sqlite3.IntegrityError, match="decision is locked"):
        conn.execute("UPDATE cases SET decision_json='{\"action\":\"decline\"}' WHERE case_id='C1'")


def test_ledger_rows_are_immutable(conn):
    _seed_case(conn)
    conn.execute("INSERT INTO sessions (session_id, order_id, owner_id, mode, nonce, started_at, status)"
                 " VALUES ('S1','O1','U1','unboxing','n','t','open')")
    conn.execute("INSERT INTO ledger (session_id, seq, segment, kind, path, sha256_b64, size, received_at) VALUES ('S1',0,0,'video','p','h',10,'t')")
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute("UPDATE ledger SET sha256_b64='x' WHERE seq=0")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO ledger (session_id, seq, segment, kind, path, sha256_b64, size, received_at) VALUES ('S1',0,0,'video','p','h2',10,'t')")  # same seq


def test_audit_chain_append_only_and_verifiable(conn):
    db.audit(conn, "User::U1", "login", {"ok": True})
    db.audit(conn, "Agent::evidence-assistant", "authz", {"decision": "deny"}, case_id="C1")
    assert db.verify_audit_chain(conn) == (True, None)
    assert db.audit_chain_status(conn, "C1") == db.ChainStatus(log_ok=True, case_ok=True, off_chain=0)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE audit SET event='x' WHERE id=1")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("DELETE FROM audit WHERE id=1")


def test_audit_chain_detects_tampering_if_triggers_are_bypassed(conn):
    db.audit(conn, "a", "e1", {})
    db.audit(conn, "a", "e2", {})
    conn.execute("DROP TRIGGER audit_no_update")  # simulate someone with raw DB access
    conn.execute("UPDATE audit SET details_json='{\"x\":1}' WHERE id=1")
    assert db.verify_audit_chain(conn) == (False, 1)


def test_init_db_adds_new_columns_to_an_old_ledger(tmp_path):
    from parcelproof.core import db

    c = db.connect(tmp_path / "old.db")
    c.execute("CREATE TABLE ledger (session_id TEXT, seq INTEGER, kind TEXT, PRIMARY KEY (session_id, seq))")
    db.init_db(c)
    db.init_db(c)  # idempotent
    assert "step" in {r[1] for r in c.execute("PRAGMA table_info(ledger)")}
    c.close()


def test_audit_chain_survives_concurrent_writers(tmp_path):
    # Two API requests at the same moment once both read the same last hash and forked the chain.
    import threading

    path = tmp_path / "race.db"
    setup = db.connect(path)
    db.init_db(setup)
    setup.close()
    start = threading.Barrier(4)

    def write(n):
        conn = db.connect(path)
        start.wait()
        for i in range(60):
            db.audit(conn, f"User::{n}", "authz", {"i": i})
        conn.close()

    threads = [threading.Thread(target=write, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    check = db.connect(path)
    assert check.execute("SELECT COUNT(*) FROM audit").fetchone()[0] == 240
    assert db.verify_audit_chain(check) == (True, None)


def _forked_audit(conn, prev_hash, actor, event, details, case_id=None):
    """Writes a row the way db.audit does, but onto any earlier hash: how the old race forked the chain."""
    ts, details_json = "2026-12-18T14:15:21.472Z", db.dumps(details)
    digest = hashlib.sha256(f"{prev_hash}|{case_id or ''}|{ts}|{actor}|{event}|{details_json}".encode()).hexdigest()
    conn.execute("INSERT INTO audit (case_id, ts, actor, event, details_json, prev_hash, hash) VALUES (?,?,?,?,?,?,?)",
                 (case_id, ts, actor, event, details_json, prev_hash, digest))
    return digest


def test_chain_status_keeps_a_case_intact_when_a_fork_left_another_row_off_the_chain(conn):
    # Before the atomic append (18 Dec), two requests at once could chain onto the same row. The strict check
    # fails for the whole log, but every row of C1 is still on the chain from the newest row back to genesis.
    db.audit(conn, "User::U1", "authz", {"i": 1}, case_id="C1")
    base = db.audit(conn, "User::U1", "authz", {"i": 2})
    _forked_audit(conn, base, "User::U2", "authz", {"i": 3})  # lost the race: nothing chains onto it
    _forked_audit(conn, base, "User::U2", "authz", {"i": 4})  # chained onto the same row
    db.audit(conn, "Worker::analysis", "report_signed", {}, case_id="C1")
    assert db.verify_audit_chain(conn) == (False, 4)
    assert db.audit_chain_status(conn, "C1") == db.ChainStatus(log_ok=False, case_ok=True, off_chain=1)


def test_chain_status_flags_a_case_whose_row_is_off_the_chain(conn):
    base = db.audit(conn, "User::U1", "authz", {"i": 1}, case_id="C2")
    _forked_audit(conn, base, "User::U2", "authz", {"i": 2}, case_id="C1")  # off the chain, and it's C1's
    _forked_audit(conn, base, "User::U2", "authz", {"i": 3})
    assert db.audit_chain_status(conn, "C1") == db.ChainStatus(log_ok=False, case_ok=False, off_chain=1)
    assert db.audit_chain_status(conn, "C2") == db.ChainStatus(log_ok=False, case_ok=True, off_chain=1)


def test_chain_status_after_tampering_marks_no_case_intact(conn):
    db.audit(conn, "a", "e1", {}, case_id="C1")
    db.audit(conn, "a", "e2", {}, case_id="C2")
    conn.execute("DROP TRIGGER audit_no_update")  # simulate someone with raw DB access
    conn.execute("UPDATE audit SET details_json='{\"x\":1}' WHERE id=1")
    assert db.audit_chain_status(conn, "C2") == db.ChainStatus(log_ok=False, case_ok=False, off_chain=1)
    conn.execute("UPDATE audit SET hash='f' || substr(hash, 2) WHERE id=1")  # a re-hashed row breaks the link instead
    assert db.audit_chain_status(conn, "C2").case_ok is False


def test_chain_status_of_an_empty_log(conn):
    assert db.audit_chain_status(conn, "C1") == db.ChainStatus(log_ok=True, case_ok=True, off_chain=0)
