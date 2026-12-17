import base64
import time

from parcelproof.core import crypto
from parcelproof.core.ids import new_nonce, new_ulid


def test_ulid_shape_and_order():
    a = new_ulid(now_ms=1_700_000_000_000)
    b = new_ulid(now_ms=1_700_000_000_001)
    assert len(a) == 26 and a.isalnum() and a.upper() == a
    assert a[:10] < b[:10]
    assert len(new_nonce()) == 32


def test_chain_matches_manual_computation():
    rows = [(0, crypto.sha256_b64(b"a"), "2026-12-17T06:00:02.000Z"),
            (1, crypto.sha256_b64(b"b"), "2026-12-17T06:00:04.000Z")]
    h0 = crypto.sha256_bytes(b"S|N|2026-12-17T06:00:00.000Z")
    h1 = crypto.sha256_bytes(f"{h0.hex()}|0|{rows[0][1]}|{rows[0][2]}".encode())
    h2 = crypto.sha256_bytes(f"{h1.hex()}|1|{rows[1][1]}|{rows[1][2]}".encode())
    assert crypto.chain_head("S", "N", "2026-12-17T06:00:00.000Z", rows) == h2.hex()


def test_chain_changes_when_any_field_changes():
    base = [(0, crypto.sha256_b64(b"a"), "t1")]
    head = crypto.chain_head("S", "N", "t0", base)
    assert crypto.chain_head("S", "N", "t0", [(0, crypto.sha256_b64(b"x"), "t1")]) != head
    assert crypto.chain_head("S", "N", "t0", [(0, base[0][1], "t2")]) != head
    assert crypto.chain_head("S", "N2", "t0", base) != head


def test_sign_raw_is_64_bytes_and_verifies(tmp_path):
    key = crypto.load_or_create_signing_key(tmp_path / "k.pem")
    msg = crypto.canonical_json({"b": 2, "a": [1, "x"]})
    assert msg == b'{"a":[1,"x"],"b":2}'
    sig = crypto.sign_raw(key, msg)
    assert len(base64.b64decode(sig)) == 64
    pub = crypto.load_public_key_pem(crypto.public_key_pem(key))
    assert crypto.verify_raw(pub, msg, sig)
    assert not crypto.verify_raw(pub, msg + b" ", sig)
    tampered = bytearray(base64.b64decode(sig))
    tampered[5] ^= 1
    assert not crypto.verify_raw(pub, msg, base64.b64encode(bytes(tampered)).decode())
    assert not crypto.verify_raw(pub, msg, "not base64!")


def test_signing_key_is_reused_and_private(tmp_path):
    p = tmp_path / "k.pem"
    k1 = crypto.load_or_create_signing_key(p)
    k2 = crypto.load_or_create_signing_key(p)
    assert crypto.public_key_pem(k1) == crypto.public_key_pem(k2)
    assert oct(p.stat().st_mode & 0o777) == "0o600"


def test_tokens_check_signature_audience_and_expiry():
    secret = b"s" * 32
    tok = crypto.make_token(secret, {"sub": "U1"}, ttl_s=60, audience="auth")
    assert crypto.read_token(secret, tok, "auth")["sub"] == "U1"
    assert crypto.read_token(secret, tok, "media") is None
    assert crypto.read_token(b"x" * 32, tok, "auth") is None
    assert crypto.read_token(secret, tok + "x", "auth") is None
    expired = crypto.make_token(secret, {"sub": "U1"}, ttl_s=-1, audience="auth")
    assert crypto.read_token(secret, expired, "auth") is None
    assert crypto.read_token(secret, "garbage", "auth") is None


def test_password_hashing():
    h = crypto.hash_password("hunter2")
    assert h.startswith("scrypt$") and "hunter2" not in h
    assert crypto.verify_password("hunter2", h)
    assert not crypto.verify_password("hunter3", h)
    assert not crypto.verify_password("x", "md5$abc")


def test_seal_round_trip_and_tamper():
    secret = b"k" * 32
    text = crypto.make_seal(secret, "ORD-1001", "abcd")
    assert crypto.verify_seal(secret, text) == "ORD-1001"
    assert crypto.verify_seal(secret, text.replace("ORD-1001", "ORD-1002")) is None
    assert crypto.verify_seal(b"z" * 32, text) is None
    assert crypto.verify_seal(secret, "hello") is None


def test_token_expiry_uses_wall_clock():
    secret = b"s" * 32
    tok = crypto.make_token(secret, {}, ttl_s=1, audience="a")
    assert crypto.read_token(secret, tok, "a") is not None
    time.sleep(1.1)
    assert crypto.read_token(secret, tok, "a") is None
