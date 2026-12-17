"""Create the signing key and HMAC secrets in ~/.parcelproof (once), and publish the public key in keys/.

Usage: backend/.venv/bin/python scripts/init_keys.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from parcelproof.core import keys
from parcelproof.core.config import settings


def main() -> int:
    keys.signing_key()
    keys.token_secret()
    keys.seal_secret()
    pem = keys.public_pem()
    pub = keys.PUBLIC_KEY_FILE
    pub.parent.mkdir(parents=True, exist_ok=True)
    if pub.exists() and pub.read_text() != pem:
        print(f"WARNING: {pub} holds a different public key than {settings().secrets_dir}/signing_key.pem.")
        print("Reports signed with the old key will no longer verify against the published key.")
        print("Not overwriting. Delete keys/signing-public.pem yourself if you really rotated the key.")
        return 1
    pub.write_text(pem)
    print(f"secrets dir : {settings().secrets_dir}")
    print(f"public key  : {pub}")
    print(f"fingerprint : {keys.fingerprint()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
