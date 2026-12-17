"""ULID generation (26-char Crockford base32: 48-bit ms timestamp + 80 random bits)."""

import secrets
import time

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _encode(value: int, length: int) -> str:
    out = []
    for _ in range(length):
        out.append(_ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(out))


def new_ulid(now_ms: int | None = None) -> str:
    ts = int(time.time() * 1000) if now_ms is None else now_ms
    rand = secrets.randbits(80)
    return _encode(ts, 10) + _encode(rand, 16)


def new_nonce() -> str:
    """128-bit random nonce, hex encoded."""
    return secrets.token_hex(16)
