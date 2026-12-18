"""Builds finalized captures straight into the database and evidence store, the way the API would,
from ffmpeg-generated video. Used by the pipeline and worker tests."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

from parcelproof.core import db, storage
from parcelproof.core.crypto import sha256_b64
from parcelproof.core.ids import new_nonce, new_ulid
from parcelproof.core.timeutil import iso, utcnow

ROOT = Path(__file__).resolve().parents[1]
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def seed() -> None:
    spec = importlib.util.spec_from_file_location("seed", ROOT / "scripts" / "seed.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main([])


def make_video(path: Path, seconds: float, size: str = "320x240", rate: int = 10) -> bytes:
    """A sharp, bright, moving test pattern as fragmented MP4 (what MediaRecorder produces)."""
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=duration={seconds}:size={size}:rate={rate}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", str(rate * 2),
         "-movflags", "frag_keyframe+empty_moov+default_base_moof", str(path)],
        check=True,
    )
    return path.read_bytes()


def make_still(path: Path, size: str = "640x480") -> bytes:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=1", "-frames:v", "1",
         "-q:v", "3", str(path)],
        check=True,
    )
    return path.read_bytes()


def make_capture(
    tmp: Path,
    order_id: str = "ORD-1003",
    segments: tuple[float, ...] = (6.0, 8.0),
    events: list[tuple[int, str, str | None, int | None]] | None = None,
    stills: tuple[str, ...] = ("flatlay",),
    claim: dict | None = None,
    still_data: dict[str, bytes] | None = None,
) -> tuple[str, str]:
    """Returns (case_id, session_id). `events` are (segment, type, step, offset_ms). `claim` defaults to
    "all good"; `still_data[step]` replaces the generated test-pattern still for that step."""
    events = events if events is not None else [
        (0, "segment_start", None, None), (0, "step", "label", 0), (0, "step", "sealed", 2000),
        (0, "step", "open", 4000), (0, "interrupted", None, 6000),
        (1, "segment_start", None, None), (1, "step", "open", 0), (1, "step", "unpack", 1000),
        (1, "step", "flatlay", 3000), (1, "step", "empty_box", 6000), (1, "stop", None, 8000),
    ]
    with db.session_scope() as conn:
        db.init_db(conn)
        order = db.row(conn, "SELECT * FROM orders WHERE order_id=?", (order_id,))
        session_id, case_id = new_ulid(), new_ulid()
        start = utcnow() - timedelta(seconds=sum(segments) + 5)
        conn.execute(
            "INSERT INTO sessions (session_id, order_id, owner_id, case_id, mode, nonce, started_at, finalized_at,"
            " status, mime_type) VALUES (?,?,?,?,?,?,?,?, 'finalized', 'video/mp4')",
            (session_id, order_id, order["customer_id"], case_id, "unboxing", new_nonce(), iso(start), iso(utcnow())),
        )
        seq = 0
        clock = start
        for seg, seconds in enumerate(segments):
            data = make_video(tmp / f"seg{seg}.mp4", seconds)
            clock += timedelta(seconds=seconds)
            _put(conn, session_id, seq, seg, "video", "mp4", data, iso(clock), None)
            seq += 1
        for step in stills:
            data = (still_data or {}).get(step) or make_still(tmp / f"still{seq}.jpg")
            _put(conn, session_id, seq, len(segments) - 1, "still", "jpg", data, iso(clock), step)
            seq += 1
        for seg, typ, step, offset in events:
            conn.execute(
                "INSERT INTO session_events (session_id, type, step, offset_ms, segment, received_at)"
                " VALUES (?,?,?,?,?,?)",
                (session_id, typ, step, offset, seg, iso(utcnow())),
            )
        now = iso(utcnow())
        conn.execute(
            "INSERT INTO cases (case_id, order_id, customer_id, seller_id, session_ids_json, claim_json,"
            " claim_stated_at, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?, 'queued', ?, ?)",
            (case_id, order_id, order["customer_id"], order["seller_id"], db.dumps([session_id]),
             db.dumps({**(claim or {"all_good": True, "items": [], "note": None}), "stated_at": now}), now, now, now),
        )
        conn.execute("INSERT INTO jobs (job_id, case_id, status, created_at, updated_at) VALUES (?,?, 'queued', ?, ?)",
                     (new_ulid(), case_id, now, now))
    return case_id, session_id


def _put(conn, session_id, seq, segment, kind, ext, data, received_at, step) -> None:
    path = storage.chunk_path(session_id, seq, ext)
    storage.write_once(path, data)
    conn.execute(
        "INSERT INTO ledger (session_id, seq, segment, kind, path, sha256_b64, size, received_at, step)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (session_id, seq, segment, kind, storage.relative_to_data(path), sha256_b64(data), len(data), received_at, step),
    )
