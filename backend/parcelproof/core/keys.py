"""Secrets kept outside the repo in PP_SECRETS_DIR (default ~/.parcelproof), created on first use."""

from __future__ import annotations

from functools import lru_cache

from cryptography.hazmat.primitives.asymmetric import ec

from parcelproof.core.config import REPO_ROOT, settings
from parcelproof.core.crypto import (
    load_or_create_secret,
    load_or_create_signing_key,
    public_key_fingerprint,
    public_key_pem,
)

PUBLIC_KEY_FILE = REPO_ROOT / "keys" / "signing-public.pem"


@lru_cache(maxsize=1)
def signing_key() -> ec.EllipticCurvePrivateKey:
    return load_or_create_signing_key(settings().secrets_dir / "signing_key.pem")


@lru_cache(maxsize=1)
def token_secret() -> bytes:
    return load_or_create_secret(settings().secrets_dir / "token_secret")


@lru_cache(maxsize=1)
def seal_secret() -> bytes:
    return load_or_create_secret(settings().secrets_dir / "seal_secret")


def public_pem() -> str:
    return public_key_pem(signing_key())


def fingerprint() -> str:
    return public_key_fingerprint(signing_key())
