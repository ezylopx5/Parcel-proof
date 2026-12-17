"""Check a signed case from the command line, like the public Verify page does.

python scripts/verify_case.py CASE_ID

The signature is checked against keys/signing-public.pem (the key published in the repo), then every file
the manifest lists is re-hashed. Exit code 0 when everything matches.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from parcelproof.core import db, keys
from parcelproof.core.crypto import load_public_key_pem, public_key_fingerprint
from parcelproof.pipeline.sign import verify_stored


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    case_id = argv[0]
    pub = load_public_key_pem(keys.PUBLIC_KEY_FILE.read_text())
    with db.session_scope() as conn:
        row = db.row(conn, "SELECT signature_b64 FROM cases WHERE case_id=?", (case_id,))
    if not row or not row["signature_b64"]:
        print(f"{case_id}: no signed report")
        return 2
    result = verify_stored(case_id, pub, row["signature_b64"])
    print(f"key        {public_key_fingerprint(pub)} (keys/signing-public.pem)")
    print(f"signature  {'ok' if result['signature_ok'] else 'INVALID'}")
    print(f"files      {result['files_checked']} checked, {len(result['failures'])} problem(s)")
    for f in result["failures"]:
        print(f"  FAIL  {f['path']}: {f['problem']}")
    print("VERIFIED" if result["ok"] else "VERIFICATION FAILED")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
