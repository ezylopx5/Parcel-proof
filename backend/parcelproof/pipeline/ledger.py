"""Step 1, seal the ledger: re-hash every stored chunk from its bytes, find sequence gaps and slow
arrivals, rebuild the hash chain, and record interruptions. Nothing here trusts the client."""

from __future__ import annotations

import itertools
from typing import Any

from parcelproof.core import storage
from parcelproof.core.crypto import chain_head, sha256_b64
from parcelproof.core.timeutil import parse_iso
from parcelproof.pipeline.context import SessionData


def _seconds_between(a: str, b: str) -> float:
    return (parse_iso(b) - parse_iso(a)).total_seconds()


def seal_session(sess: SessionData, integrity_cfg: dict[str, Any]) -> dict[str, Any]:
    max_gap = float(integrity_cfg.get("max_gap_seconds", 6))
    rows = sess.chunks
    problems: list[dict[str, Any]] = []
    for r in rows:
        try:
            data = storage.from_data(r["path"]).read_bytes()
        except (FileNotFoundError, ValueError):
            problems.append({"seq": r["seq"], "problem": "file_missing"})
            continue
        if len(data) != r["size"]:
            problems.append({"seq": r["seq"], "problem": "size_changed"})
        elif sha256_b64(data) != r["sha256_b64"]:
            problems.append({"seq": r["seq"], "problem": "hash_mismatch"})

    seqs = [r["seq"] for r in rows]
    missing_seq = sorted(set(range(max(seqs) + 1)) - set(seqs)) if seqs else []
    head = chain_head(
        sess.session_id, sess.row["nonce"], sess.row["started_at"],
        [(r["seq"], r["sha256_b64"], r["received_at"]) for r in rows],
    )

    # Slow arrivals: a live recording sends a chunk every ~2 s, so a long silence inside a segment is noted.
    gaps: list[dict[str, Any]] = []
    videos = sess.videos
    if videos:
        first = _seconds_between(sess.row["started_at"], videos[0]["received_at"])
        if first > max_gap:
            gaps.append({"segment": videos[0]["segment"], "after_seq": None, "seconds": round(first, 2)})
    for prev, cur in itertools.pairwise(videos):
        if prev["segment"] != cur["segment"]:
            continue
        s = _seconds_between(prev["received_at"], cur["received_at"])
        if s > max_gap:
            gaps.append({"segment": cur["segment"], "after_seq": prev["seq"], "seconds": round(s, 2)})

    interruptions = [
        {"segment": e["segment"], "offset_ms": e["offset_ms"], "received_at": e["received_at"]}
        for e in sess.events
        if e["type"] == "interrupted"
    ]
    wall_s = _seconds_between(sess.row["started_at"], videos[-1]["received_at"]) if videos else 0.0
    return {
        "session_id": sess.session_id,
        "started_at": sess.row["started_at"],
        "chunks": len(rows),
        "video_chunks": len(videos),
        "stills": len(sess.stills),
        "bytes": sum(r["size"] for r in rows),
        "missing_seq": missing_seq,
        "file_problems": problems,
        "files_ok": not problems,
        "chain_head": head,
        "arrival_gaps": gaps,
        "interruptions": interruptions,
        "segments": sorted({r["segment"] for r in videos}),
        "wall_s": round(wall_s, 3),
    }


def pace_check(wall_s: float, media_s: float, tolerance_s: float) -> dict[str, Any]:
    """A live recording can't reach the server faster than it was filmed: wall ≥ media − tolerance."""
    return {
        "wall_s": round(wall_s, 3),
        "media_s": round(media_s, 3),
        "tolerance_s": tolerance_s,
        "ok": wall_s >= media_s - tolerance_s,
    }
