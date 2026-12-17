"""Integrity demo: flip one byte of a signed case's joined video, show that verification names the file,
then flip it back.

python scripts/tamper_test.py CASE_ID            flip one byte of original-0, then verify (expect FAILED)
python scripts/tamper_test.py CASE_ID --restore  flip the same byte back, then verify (expect VERIFIED)

The flip is an XOR, so --restore puts back the exact original bytes; a marker in data/derived/ remembers
which byte. While flipped, the public Verify page shows "Verification failed" and names the file.
"""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from parcelproof.core import db, keys, storage
from parcelproof.core.crypto import load_public_key_pem
from parcelproof.pipeline.sign import verify_stored


def flip(path: Path, offset: int) -> None:
    mode = path.stat().st_mode
    os.chmod(path, mode | stat.S_IWUSR)
    try:
        with path.open("r+b") as f:
            f.seek(offset)
            b = f.read(1)
            f.seek(offset)
            f.write(bytes([b[0] ^ 0x01]))
    finally:
        os.chmod(path, mode)


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        return 2
    case_id = args[0]
    marker = storage.derived_case_dir(case_id) / "tampered.json"
    with db.session_scope() as conn:
        row = db.row(conn, "SELECT signature_b64, session_ids_json FROM cases WHERE case_id=?", (case_id,))
    if not row or not row["signature_b64"]:
        print(f"{case_id}: no signed report")
        return 2
    if "--restore" in argv:
        if not marker.exists():
            print("Nothing to restore: this case wasn't tampered with by this script.")
            return 1
        m = json.loads(marker.read_text())
        flip(storage.from_data(m["path"]), m["offset"])
        marker.unlink()
        print(f"Restored byte {m['offset']} of {m['path']}")
    else:
        if marker.exists():
            print("Already tampered; run with --restore first.")
            return 1
        sid = db.loads(row["session_ids_json"])[0]
        target = storage.session_dir(sid) / "original-0.mp4"
        if not target.exists():
            target = storage.session_dir(sid) / "original-0.webm"
        offset = target.stat().st_size // 2
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps({"path": storage.relative_to_data(target), "offset": offset}))
        flip(target, offset)
        print(f"Flipped one bit of byte {offset} in {storage.relative_to_data(target)}")
    result = verify_stored(case_id, load_public_key_pem(keys.PUBLIC_KEY_FILE.read_text()), row["signature_b64"])
    for f in result["failures"]:
        print(f"  FAIL  {f['path']}: {f['problem']}")
    print("VERIFIED" if result["ok"] else "VERIFICATION FAILED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
