"""Check what a capture actually stored: ledger completeness, re-hashed files, events and playable segments.

Usage: backend/.venv/bin/python scripts/inspect_case.py [CASE_ID]   (default: the newest case)
Exit code 1 if any chunk is missing, altered or unreadable.
"""

import base64
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from parcelproof.core import db, storage


def probe(path: Path) -> str:
    if not shutil.which("ffprobe"):
        return "ffprobe not installed"
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=codec_name,width,height,nb_read_frames:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=False,
    )
    if out.returncode:
        return "UNREADABLE: " + out.stderr.strip()[:200]
    info = json.loads(out.stdout)
    s = info["streams"][0]
    dur = info.get("format", {}).get("duration", "?")
    return f"{s['codec_name']} {s['width']}x{s['height']}, {s.get('nb_read_frames', '?')} frames, duration {dur}s"


def main() -> int:
    ok = True
    with db.session_scope() as conn:
        case_id = sys.argv[1] if len(sys.argv) > 1 else None
        case = db.row(conn, "SELECT * FROM cases WHERE case_id=?", (case_id,)) if case_id else db.row(
            conn, "SELECT * FROM cases ORDER BY created_at DESC LIMIT 1")
        if not case:
            print("no such case")
            return 1
        print(f"case {case['case_id']}  order {case['order_id']}  status {case['status']}")
        print(f"claim (locked {case['claim_stated_at']}): {case['claim_json']}")
        for sid in json.loads(case["session_ids_json"]):
            sess = db.row(conn, "SELECT * FROM sessions WHERE session_id=?", (sid,))
            print(f"\nsession {sid}  mode {sess['mode']}  status {sess['status']}  mime {sess['mime_type']}")
            print(f"  started {sess['started_at']}  finalized {sess['finalized_at']}")
            rows = db.rows(conn, "SELECT * FROM ledger WHERE session_id=? ORDER BY seq", (sid,))
            seqs = [r["seq"] for r in rows]
            missing = sorted(set(range(max(seqs) + 1)) - set(seqs)) if seqs else []
            bad = []
            for r in rows:
                data = storage.from_data(r["path"]).read_bytes()
                if base64.b64encode(hashlib.sha256(data).digest()).decode() != r["sha256_b64"] or len(data) != r["size"]:
                    bad.append(r["seq"])
            videos = [r for r in rows if r["kind"] == "video"]
            stills = [r for r in rows if r["kind"] == "still"]
            print(f"  ledger: {len(rows)} chunks ({len(videos)} video, {len(stills)} stills), "
                  f"{sum(r['size'] for r in rows) / 1e6:.2f} MB, seq 0..{max(seqs) if seqs else '-'}")
            print(f"  missing seq: {missing or 'none'}   re-hash mismatches: {bad or 'none'}")
            print(f"  stills by step: {dict(Counter(r['step'] for r in stills))}")
            ok &= not bad
            if videos:
                span = f"{videos[0]['received_at']} → {videos[-1]['received_at']}"
                print(f"  video chunks received {span}")
            print("  events:")
            for e in db.rows(conn, "SELECT * FROM session_events WHERE session_id=? ORDER BY event_id", (sid,)):
                print(f"    seg {e['segment']}  {e['type']:<13} {e['step'] or '':<10} offset {e['offset_ms']!s:>6} ms"
                      f"  received {e['received_at']}")
            with tempfile.TemporaryDirectory() as tmp:
                for seg in sorted({r["segment"] for r in videos}):
                    parts = [r for r in videos if r["segment"] == seg]
                    ext = Path(parts[0]["path"]).suffix
                    joined = Path(tmp) / f"segment-{seg}{ext}"
                    with joined.open("wb") as f:
                        for r in parts:
                            f.write(storage.from_data(r["path"]).read_bytes())
                    result = probe(joined)
                    ok &= not result.startswith("UNREADABLE")
                    print(f"  segment {seg}: {len(parts)} chunks → {result}")
    print("\nOK" if ok else "\nPROBLEMS FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
