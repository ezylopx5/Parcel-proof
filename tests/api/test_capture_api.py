"""M1 API: login, orders, capture session, hash-checked chunks, events, finalize with a locked claim."""

import base64
import hashlib
import importlib.util
import os
import sqlite3
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]

PASSWORD = "parcelproof-demo"


def _b64sha(data: bytes) -> str:
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


@pytest.fixture(scope="module")
def client():
    spec = importlib.util.spec_from_file_location("seed", ROOT / "scripts" / "seed.py")
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    seed.main([])
    from parcelproof.api.main import create_app

    with TestClient(create_app(), base_url="http://127.0.0.1:8000") as c:
        yield c


def _login(client, email: str) -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def asha(client):
    return _login(client, "asha@demo.parcelproof")


@pytest.fixture(scope="module")
def ravi(client):
    return _login(client, "ravi@demo.parcelproof")


@pytest.fixture(scope="module")
def meera(client):
    return _login(client, "meera@demo.parcelproof")


def _start(client, who, order_id="ORD-1001", mode="unboxing"):
    return client.post("/api/sessions", json={"order_id": order_id, "mode": mode}, headers=who)


def _put(client, who, sid, seq, data, *, kind="video", ctype="video/mp4", sha=None, segment=0, step=None):
    headers = {**who, "Content-Type": ctype, "X-Chunk-Sha256": sha or _b64sha(data),
               "X-Chunk-Kind": kind, "X-Chunk-Segment": str(segment)}
    if step:
        headers["X-Chunk-Step"] = step
    return client.put(f"/api/sessions/{sid}/chunks/{seq}", content=data, headers=headers)


# ---------------------------------------------------------------- auth and orders


def test_login_rejects_bad_password(client):
    r = client.post("/api/auth/login", json={"email": "asha@demo.parcelproof", "password": "nope"})
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "bad_credentials", "message": "email or password is wrong"}}


def test_requests_without_token_are_refused(client):
    assert client.get("/api/orders").status_code == 401
    assert client.get("/api/orders", headers={"Authorization": "Bearer forged.token"}).status_code == 401


def test_me_hides_password_hash(client, asha):
    body = client.get("/api/me", headers=asha).json()
    assert body["role"] == "customer" and "password_hash" not in body


def test_customer_sees_only_own_orders(client, asha):
    r = client.get("/api/orders", headers=asha)
    assert r.status_code == 200
    assert [o["order_id"] for o in r.json()] == ["ORD-1001", "ORD-1002", "ORD-1003"]


def test_order_detail_and_cross_customer_denial(client, asha, ravi, meera):
    r = client.get("/api/orders/ORD-1001", headers=asha)
    assert r.status_code == 200
    assert {i["item_id"] for i in r.json()["items"]} == {"heater", "remote", "cord", "manual"}
    assert client.get("/api/orders/ORD-1001", headers=ravi).status_code == 403
    assert client.get("/api/orders/ORD-1001", headers=meera).status_code == 200  # seller's reviewer
    assert client.get("/api/orders", headers=meera).status_code == 403  # reviewers use the queue
    assert client.get("/api/orders/ORD-9999", headers=asha).status_code == 404


# ---------------------------------------------------------------- capture


def test_start_session_rules(client, asha, ravi, meera):
    r = _start(client, asha)
    assert r.status_code == 201
    body = r.json()
    assert body["steps"] == ["label", "sealed", "open", "unpack", "flatlay", "empty_box"]
    assert body["chunk_seconds"] == 2 and body["max_chunk_bytes"] == 8 * 1024 * 1024
    assert len(body["nonce"]) == 32
    assert _start(client, ravi).status_code == 403  # not Ravi's order
    assert _start(client, meera).status_code == 403  # reviewers record packing, not unboxing
    assert _start(client, meera, mode="packing").status_code == 201


def test_chunk_upload_is_hash_checked_and_write_once(client, asha, ravi):
    from parcelproof.core import db, storage

    sid = _start(client, asha).json()["session_id"]
    data = os.urandom(4096)

    r = _put(client, asha, sid, 0, data, ctype="video/mp4;codecs=avc1")
    assert r.status_code == 200, r.text
    receipt = r.json()
    assert receipt["sha256_b64"] == _b64sha(data) and receipt["duplicate"] is False

    again = _put(client, asha, sid, 0, data)  # client retry after a lost response
    assert again.status_code == 200 and again.json()["duplicate"] is True
    assert again.json()["received_at"] == receipt["received_at"]

    other = os.urandom(4096)
    assert _put(client, asha, sid, 0, other).status_code == 409  # same seq, different bytes

    bad = _put(client, asha, sid, 1, other, sha=_b64sha(data))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "checksum_mismatch"

    assert _put(client, asha, sid, 1, other, sha="not-base64!").status_code == 422
    assert _put(client, asha, sid, 1, other, ctype="text/plain").status_code == 415
    assert _put(client, asha, sid, 1, other, kind="still", ctype="video/mp4").status_code == 415
    assert _put(client, asha, sid, 1, b"").status_code == 422
    assert _put(client, ravi, sid, 1, other).status_code == 403  # someone else's session

    big = b"\0" * (8 * 1024 * 1024 + 1)
    assert _put(client, asha, sid, 1, big).status_code == 413

    still = os.urandom(2048)
    assert _put(client, asha, sid, 1, still, kind="still", ctype="image/jpeg", step="dance").status_code == 422
    assert _put(client, asha, sid, 1, still, kind="still", ctype="image/jpeg", step="flatlay").status_code == 200

    with db.session_scope() as conn:
        rows = db.rows(conn, "SELECT * FROM ledger WHERE session_id=? ORDER BY seq", (sid,))
        sess = db.row(conn, "SELECT mime_type FROM sessions WHERE session_id=?", (sid,))
    assert [(r["seq"], r["kind"], r["step"], r["size"]) for r in rows] == [
        (0, "video", None, 4096), (1, "still", "flatlay", 2048)]
    assert sess["mime_type"] == "video/mp4"
    stored = storage.from_data(rows[0]["path"])
    assert stored.read_bytes() == data
    assert not stored.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)  # read-only


def test_events(client, asha):
    sid = _start(client, asha).json()["session_id"]
    ok = client.post(f"/api/sessions/{sid}/events", headers=asha,
                     json={"type": "segment_start", "segment": 0, "mime_type": "video/webm;codecs=vp9"})
    assert ok.status_code == 201
    assert client.post(f"/api/sessions/{sid}/events", headers=asha,
                       json={"type": "step", "step": "label", "offset_ms": 1200}).status_code == 201
    missing = client.post(f"/api/sessions/{sid}/events", headers=asha, json={"type": "skip"})
    assert missing.status_code == 422
    unknown = client.post(f"/api/sessions/{sid}/events", headers=asha, json={"type": "step", "step": "dance"})
    assert unknown.status_code == 422
    extra = client.post(f"/api/sessions/{sid}/events", headers=asha,
                        json={"type": "stop", "received_at": "2020-01-01T00:00:00Z"})
    assert extra.status_code == 422  # the server sets times, never the client


def test_finalize_locks_the_claim(client, asha, ravi, meera):
    from parcelproof.core import db

    sid = _start(client, asha, order_id="ORD-1002").json()["session_id"]
    assert _put(client, asha, sid, 0, os.urandom(1000)).status_code == 200
    url = f"/api/sessions/{sid}/finalize"

    def claim(**kw):
        return {"claim": {"all_good": False, "items": [], "note": None, **kw}}

    assert client.post(url, headers=asha, json=claim(items=[{"item_id": "heater", "type": "missing"}])) \
        .json()["error"]["code"] == "unknown_item"  # heater isn't in the hamper
    assert client.post(url, headers=asha, json=claim(items=[{"item_id": "mug", "type": "missing"}] * 2)) \
        .json()["error"]["code"] == "duplicate_item"
    assert client.post(url, headers=asha, json=claim()).json()["error"]["code"] == "empty_claim"
    assert client.post(url, headers=asha, json=claim(all_good=True, items=[{"item_id": "mug", "type": "wrong"}])) \
        .json()["error"]["code"] == "inconsistent_claim"
    assert client.post(url, headers=ravi, json=claim(note="x")).status_code == 403

    r = client.post(url, headers=asha, json=claim(items=[{"item_id": "mug", "type": "missing"}], note="no mug"))
    assert r.status_code == 200, r.text
    case_id = r.json()["case_id"]
    assert r.json()["chunks_received"] == 1

    # After finalize the session is closed: no more chunks, no second claim.
    assert _put(client, asha, sid, 1, os.urandom(10)).status_code == 403
    assert client.post(url, headers=asha, json=claim(note="changed my mind")).status_code == 403

    case = client.get(f"/api/cases/{case_id}", headers=asha)
    assert case.status_code == 200
    assert case.json()["status"] == "queued"
    assert case.json()["claim"]["items"] == [{"item_id": "mug", "type": "missing"}]
    assert "mug" in {i["item_id"] for i in case.json()["items"]}
    assert case.json()["waiting_for_model_host"] is False
    assert client.get(f"/api/cases/{case_id}", headers=ravi).status_code == 403
    assert client.get(f"/api/cases/{case_id}", headers=meera).status_code == 200

    orders = {o["order_id"]: o for o in client.get("/api/orders", headers=asha).json()}
    assert orders["ORD-1002"]["case_id"] == case_id and orders["ORD-1002"]["case_status"] == "queued"

    with db.session_scope() as conn:
        assert db.row(conn, "SELECT status FROM jobs WHERE case_id=?", (case_id,))["status"] == "queued"
        with pytest.raises(sqlite3.DatabaseError, match="claim is locked"):
            conn.execute("UPDATE cases SET claim_json='{}' WHERE case_id=?", (case_id,))
        events = [r["event"] for r in db.rows(conn, "SELECT event FROM audit WHERE case_id=?", (case_id,))]
        assert "claim_locked" in events
        assert db.verify_audit_chain(conn) == (True, None)


def test_late_chunk_after_finalize_is_not_ledgered(client, asha):
    """A chunk that passed the Cedar check but lands after finalize must not enter the ledger."""
    from parcelproof.api.routers import sessions as sessions_router
    from parcelproof.core import db

    user = client.get("/api/me", headers=asha).json()
    sid = _start(client, asha, order_id="ORD-1003").json()["session_id"]
    r = client.post(f"/api/sessions/{sid}/finalize", headers=asha,
                    json={"claim": {"all_good": True, "items": []}})
    assert r.status_code == 200
    data = os.urandom(64)
    with db.session_scope() as conn:
        with pytest.raises(Exception) as exc:
            sessions_router._store_chunk(conn, user, sid, 0, 0, "video", "mp4", data, _b64sha(data),
                                         "2026-12-17T00:00:00.000Z", "video/mp4")
        assert getattr(exc.value, "code", None) == "session_closed"
        assert db.row(conn, "SELECT COUNT(*) AS n FROM ledger WHERE session_id=?", (sid,))["n"] == 0
    from parcelproof.core import storage

    assert not storage.chunk_path(sid, 0, "mp4").exists()


def test_login_is_throttled_per_email(client):
    from parcelproof.api.routers import auth

    auth._failures.clear()
    bad = {"email": "ravi@demo.parcelproof", "password": "wrong-password"}
    codes = [client.post("/api/auth/login", json=bad).status_code for _ in range(auth.MAX_FAILURES + 1)]
    assert codes == [401] * auth.MAX_FAILURES + [429]
    assert client.post("/api/auth/login", json={**bad, "password": PASSWORD}).status_code == 429  # still locked
    assert client.post("/api/auth/login", json={"email": "asha@demo.parcelproof", "password": PASSWORD}).status_code == 200
    auth._failures.clear()
    assert client.post("/api/auth/login", json={**bad, "password": PASSWORD}).status_code == 200
