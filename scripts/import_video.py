"""Import a video recorded outside the app (for example with a phone's camera app) as a test case.

The video is re-encoded the way the phone's recorder writes it (fragmented MP4, one fragment every 2 s) and
split into ledger chunks. Steps are marked from the times you give, and stills are taken from the source at
full resolution. It never pretends to be a live capture:
- every server time is the import time, so the pace check fails and the report shows "faster than live";
- the audit log records `session_imported` with the source file's name, SHA-256 and creation time.

Usage:
  python scripts/import_video.py VIDEO --order ORD-1007 \
      --steps label=0,sealed=4,open=22,unpack=26,empty_box=47,flatlay=50 [--missing simtool] [--wrong phone]
      [--damaged x] [--note TEXT] [--stills label=1,flatlay=50,flatlay=51,flatlay=52] [--height 720]

Without --missing/--wrong/--damaged the claim is "all good". The case is queued for the worker like any other.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from parcelproof.core import db, storage
from parcelproof.core.crypto import sha256_b64
from parcelproof.core.ids import new_nonce, new_ulid
from parcelproof.core.models import STEPS
from parcelproof.core.timeutil import now_iso

CHUNK_S = 2


def parse_marks(text: str) -> list[tuple[str, float]]:
    marks = []
    for part in filter(None, (p.strip() for p in text.split(","))):
        name, _, at = part.partition("=")
        if name not in STEPS:
            raise SystemExit(f"unknown step {name!r}; steps are {', '.join(STEPS)}")
        marks.append((name, float(at)))
    return sorted(marks, key=lambda m: m[1])


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=creation_time", "-of", "json",
         str(path)], check=True, capture_output=True, text=True,
    ).stdout
    fmt = json.loads(out)["format"]
    return {"duration_s": float(fmt["duration"]), "created": fmt.get("tags", {}).get("creation_time")}


def encode(src: Path, dst: Path, height: int) -> None:
    """Fragmented MP4 with a keyframe, and so a fragment, every 2 s: what MediaRecorder hands over."""
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-an",
         "-vf", f"scale=-2:'min({height},ih)'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-force_key_frames", f"expr:gte(t,n_forced*{CHUNK_S})", "-sc_threshold", "0",
         "-movflags", "frag_keyframe+empty_moov+default_base_moof", str(dst)],
        check=True,
    )


def split_fragments(data: bytes) -> list[bytes]:
    """Chunk 0 is the init segment (ftyp, moov); each later chunk is one moof+mdat fragment."""
    boxes, pos = [], 0
    while pos < len(data):
        size = int.from_bytes(data[pos:pos + 4], "big")
        kind = data[pos + 4:pos + 8].decode("latin-1")
        if size == 1:
            size = int.from_bytes(data[pos + 8:pos + 16], "big")
        elif size == 0:
            size = len(data) - pos
        if size < 8:
            raise ValueError(f"bad MP4 box at byte {pos}")
        boxes.append((kind, data[pos:pos + size]))
        pos += size
    chunks: list[bytearray] = [bytearray()]
    for kind, box in boxes:
        if kind == "moof":
            chunks.append(bytearray())
        chunks[-1] += box
    if len(chunks) < 2 or b"".join(chunks) != data:
        raise ValueError("not a fragmented MP4")
    return [bytes(c) for c in chunks]


def still(src: Path, at: float, dst: Path) -> bytes:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", str(src), "-frames:v", "1",
                    "-q:v", "3", str(dst)], check=True)
    return dst.read_bytes()


def default_stills(marks: list[tuple[str, float]], duration: float) -> list[tuple[str, float]]:
    """One label still a second into the label step, three flat-lay stills spread across the flat-lay step."""
    out = []
    ends = {name: (marks[i + 1][1] if i + 1 < len(marks) else duration) for i, (name, _) in enumerate(marks)}
    starts = dict(marks)
    if "label" in starts:
        out.append(("label", min(starts["label"] + 1, ends["label"] - 0.1)))
    if "flatlay" in starts:
        a, b = starts["flatlay"], ends["flatlay"]
        out += [("flatlay", a + (b - a) * f) for f in (0.25, 0.5, 0.75)]
    return out


def import_video(src: Path, order_id: str, marks: list[tuple[str, float]], claim: dict,
                 stills: list[tuple[str, float]] | None = None, height: int = 720) -> dict:
    info = probe(src)
    source_sha = hashlib.sha256(src.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        enc = Path(tmp) / "import.mp4"
        encode(src, enc, height)
        chunks = split_fragments(enc.read_bytes())
        media_s = probe(enc)["duration_s"]
        shots = [(step, at, still(src, at, Path(tmp) / f"still{n}.jpg"))
                 for n, (step, at) in enumerate(stills if stills is not None else default_stills(marks, media_s))]

        with db.session_scope() as conn:
            order = db.row(conn, "SELECT * FROM orders WHERE order_id=?", (order_id,))
            if order is None:
                raise SystemExit(f"no order {order_id}; run scripts/seed.py")
            items = {i["item_id"] for i in json.loads(
                db.row(conn, "SELECT items_json FROM products WHERE product_id=?", (order["product_id"],))["items_json"])}
            unknown = {c["item_id"] for c in claim["items"]} - items
            if unknown:
                raise SystemExit(f"items not on {order_id}: {', '.join(sorted(unknown))} (has {', '.join(sorted(items))})")
            session_id, case_id, now = new_ulid(), new_ulid(), now_iso()
            with db.transaction(conn):
                conn.execute(
                    "INSERT INTO sessions (session_id, order_id, owner_id, case_id, mode, nonce, started_at,"
                    " finalized_at, status, mime_type) VALUES (?,?,?,?, 'unboxing', ?,?,?, 'finalized', 'video/mp4')",
                    (session_id, order_id, order["customer_id"], case_id, new_nonce(), now, now),
                )
                seq = 0
                for data in chunks:
                    _put(conn, session_id, seq, "video", "mp4", data, None)
                    seq += 1
                for step, _, data in shots:
                    _put(conn, session_id, seq, "still", "jpg", data, step)
                    seq += 1
                events = [("segment_start", None, None)] + [("step", s, round(at * 1000)) for s, at in marks]
                events.append(("stop", None, round(media_s * 1000)))
                for typ, step, offset in events:
                    conn.execute("INSERT INTO session_events (session_id, type, step, offset_ms, segment, received_at)"
                                 " VALUES (?,?,?,?, 0, ?)", (session_id, typ, step, offset, now_iso()))
                conn.execute(
                    "INSERT INTO cases (case_id, order_id, customer_id, seller_id, session_ids_json, claim_json,"
                    " claim_stated_at, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?, 'queued', ?, ?)",
                    (case_id, order_id, order["customer_id"], order["seller_id"], db.dumps([session_id]),
                     db.dumps({**claim, "stated_at": now}), now, now, now),
                )
                conn.execute("INSERT INTO jobs (job_id, case_id, status, created_at, updated_at)"
                             " VALUES (?,?, 'queued', ?, ?)", (new_ulid(), case_id, now, now))
                db.audit(conn, "System::import", "session_imported", {
                    "session_id": session_id, "order_id": order_id, "source_file": src.name,
                    "source_sha256": source_sha, "source_created_at": info["created"],
                    "media_s": round(media_s, 3), "chunks": len(chunks), "stills": len(shots),
                }, case_id=case_id)
    return {"case_id": case_id, "session_id": session_id, "chunks": len(chunks), "stills": len(shots),
            "media_s": round(media_s, 1)}


def _put(conn, session_id: str, seq: int, kind: str, ext: str, data: bytes, step: str | None) -> None:
    path = storage.chunk_path(session_id, seq, ext)
    storage.write_once(path, data)
    conn.execute(
        "INSERT INTO ledger (session_id, seq, segment, kind, path, sha256_b64, size, received_at, step)"
        " VALUES (?,?, 0, ?,?,?,?,?,?)",
        (session_id, seq, kind, storage.relative_to_data(path), sha256_b64(data), len(data), now_iso(), step),
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--order", required=True)
    ap.add_argument("--steps", required=True, help="step=seconds,... e.g. label=0,sealed=4,open=22")
    ap.add_argument("--stills", help="step=seconds,... (default: label +1 s, three across the flat-lay)")
    for kind in ("missing", "wrong", "damaged"):
        ap.add_argument(f"--{kind}", default="", help="comma-separated item ids")
    ap.add_argument("--note")
    ap.add_argument("--height", type=int, default=720)
    a = ap.parse_args(argv)
    if not a.video.is_file():
        raise SystemExit(f"no such file: {a.video}")
    items = [{"item_id": i.strip(), "type": kind} for kind in ("missing", "wrong", "damaged")
             for i in getattr(a, kind).split(",") if i.strip()]
    claim = {"all_good": not items, "items": items, "note": a.note}
    stills = None
    if a.stills:
        stills = [(name, float(at)) for name, _, at in (p.partition("=") for p in a.stills.split(",") if p)]
    out = import_video(a.video, a.order, parse_marks(a.steps), claim, stills, a.height)
    print(f"imported {a.video.name} as case {out['case_id']} on {a.order}: {out['media_s']} s, {out['chunks']} chunks,"
          f" {out['stills']} stills, queued for the worker")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
