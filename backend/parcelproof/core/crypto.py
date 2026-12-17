"""Hashing, the chunk hash chain, ECDSA P-256 signing, HMAC tokens, password hashing and QR seals."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature

# ---------------------------------------------------------------- hashing


def sha256_bytes(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def sha256_b64(data: bytes) -> str:
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file_b64(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return base64.b64encode(h.digest()).decode()


def canonical_json(obj: object) -> bytes:
    """Sorted keys, no whitespace, UTF-8. These exact bytes are what gets signed."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


# ---------------------------------------------------------------- chunk hash chain


def chain_genesis(session_id: str, nonce: str, started_at: str) -> bytes:
    """h0 = SHA-256("session_id|nonce|started_at")."""
    return sha256_bytes(f"{session_id}|{nonce}|{started_at}".encode())


def chain_step(prev: bytes, seq: int, chunk_sha256_b64: str, received_at: str) -> bytes:
    """h_i = SHA-256("hex(h_{i-1})|seq|sha256_b64|received_at")."""
    return sha256_bytes(f"{prev.hex()}|{seq}|{chunk_sha256_b64}|{received_at}".encode())


def chain_head(session_id: str, nonce: str, started_at: str, rows: list[tuple[int, str, str]]) -> str:
    """rows: (seq, sha256_b64, received_at) in ascending seq order. Returns the head as hex."""
    h = chain_genesis(session_id, nonce, started_at)
    for seq, digest, received_at in rows:
        h = chain_step(h, seq, digest, received_at)
    return h.hex()


# ---------------------------------------------------------------- ECDSA P-256 signing


def load_or_create_signing_key(path: Path) -> ec.EllipticCurvePrivateKey:
    if path.exists():
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise ValueError("signing key is not an EC key")
        return key
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    return key


def public_key_pem(key: ec.EllipticCurvePrivateKey | ec.EllipticCurvePublicKey) -> str:
    pub = key.public_key() if isinstance(key, ec.EllipticCurvePrivateKey) else key
    return pub.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def public_key_fingerprint(key: ec.EllipticCurvePrivateKey | ec.EllipticCurvePublicKey) -> str:
    """SHA-256 of the DER SubjectPublicKeyInfo, hex, grouped for reading."""
    pub = key.public_key() if isinstance(key, ec.EllipticCurvePrivateKey) else key
    der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    h = hashlib.sha256(der).hexdigest()
    return ":".join(h[i : i + 4] for i in range(0, 32, 4))


def sign_raw(key: ec.EllipticCurvePrivateKey, message: bytes) -> str:
    """ECDSA/SHA-256 over message; returns base64 of raw r||s (64 bytes), the format WebCrypto verifies."""
    r, s = decode_dss_signature(key.sign(message, ec.ECDSA(hashes.SHA256())))
    return base64.b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).decode()


def verify_raw(pub: ec.EllipticCurvePublicKey, message: bytes, signature_b64: str) -> bool:
    try:
        raw = base64.b64decode(signature_b64, validate=True)
    except ValueError:
        return False
    if len(raw) != 64:
        return False
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    try:
        pub.verify(der, message, ec.ECDSA(hashes.SHA256()))
        return True
    except InvalidSignature:
        return False


def load_public_key_pem(pem: str) -> ec.EllipticCurvePublicKey:
    key = serialization.load_pem_public_key(pem.encode())
    if not isinstance(key, ec.EllipticCurvePublicKey):
        raise TypeError("not an EC public key")
    return key


# ---------------------------------------------------------------- secrets on disk


def load_or_create_secret(path: Path, nbytes: int = 32) -> bytes:
    if path.exists():
        return bytes.fromhex(path.read_text().strip())
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    value = secrets.token_bytes(nbytes)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(value.hex())
    return value


# ---------------------------------------------------------------- HMAC tokens


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_dec(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def make_token(secret: bytes, payload: dict, ttl_s: int, audience: str) -> str:
    body = dict(payload, aud=audience, exp=int(time.time()) + ttl_s)
    encoded = _b64url(canonical_json(body))
    sig = _b64url(hmac.new(secret, encoded.encode(), hashlib.sha256).digest())
    return f"{encoded}.{sig}"


def read_token(secret: bytes, token: str, audience: str) -> dict | None:
    """Returns the payload if the signature, audience and expiry are all valid, else None."""
    try:
        encoded, sig = token.split(".", 1)
    except ValueError:
        return None
    expected = _b64url(hmac.new(secret, encoded.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        body = json.loads(_b64url_dec(encoded))
    except (ValueError, json.JSONDecodeError):
        return None
    if body.get("aud") != audience or int(body.get("exp", 0)) < time.time():
        return None
    return body


# ---------------------------------------------------------------- passwords (scrypt)

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${_b64url(salt)}${_b64url(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    calc = hashlib.scrypt(password.encode(), salt=_b64url_dec(salt), n=int(n), r=int(r), p=int(p), dklen=32)
    return hmac.compare_digest(calc, _b64url_dec(dk))


# ---------------------------------------------------------------- QR seal (P1)


def make_seal(secret: bytes, order_id: str, seal_nonce: str) -> str:
    """Text encoded in the QR seal: PP1|order_id|nonce|mac (mac = first 16 bytes of HMAC-SHA256)."""
    mac = hmac.new(secret, f"PP1|{order_id}|{seal_nonce}".encode(), hashlib.sha256).digest()[:16]
    return f"PP1|{order_id}|{seal_nonce}|{_b64url(mac)}"


def verify_seal(secret: bytes, text: str) -> str | None:
    """Returns the order ID if the seal text is authentic, else None."""
    parts = text.strip().split("|")
    if len(parts) != 4 or parts[0] != "PP1":
        return None
    _, order_id, nonce, _mac = parts
    return order_id if hmac.compare_digest(make_seal(secret, order_id, nonce), text.strip()) else None
