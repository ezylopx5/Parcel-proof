"""Step 2, assemble: join each segment's chunks, in seq order, into a write-once original, then make one
H.264 playback file (faststart) for the browser. Originals are evidence; playback is derived."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from parcelproof.core import storage
from parcelproof.core.crypto import sha256_b64
from parcelproof.pipeline.context import SessionData, read_json, write_json
from parcelproof.pipeline.media import probe, run


def assemble_session(sess: SessionData) -> dict[str, Any]:
    segments: list[dict[str, Any]] = []
    playback_start = 0.0
    for seg in sorted({c["segment"] for c in sess.videos}):
        parts = [c for c in sess.videos if c["segment"] == seg]
        data = b"".join(storage.from_data(c["path"]).read_bytes() for c in parts)
        ext = Path(parts[0]["path"]).suffix.lstrip(".")
        original = storage.session_dir(sess.session_id) / f"original-{seg}.{ext}"
        digest = sha256_b64(data)
        if original.exists():
            # Written by an earlier run. It must still equal the chunks it was made from.
            matches = sha256_b64(original.read_bytes()) == digest
        else:
            storage.write_once(original, data)
            matches = True
        info = probe(original)
        segments.append({
            "segment": seg,
            "path": storage.relative_to_data(original),
            "sha256_b64": digest,
            "matches_chunks": matches,
            "chunks": [c["seq"] for c in parts],
            "playback_start_s": round(playback_start, 3),
            **info,
        })
        playback_start += info["duration_s"]
    playback = build_playback(sess, segments) if segments else None
    return {
        "segments": segments,
        "media_s": round(playback_start, 3),
        "playback": storage.relative_to_data(playback) if playback else None,
    }


def build_playback(sess: SessionData, segments: list[dict[str, Any]]) -> Path:
    out_dir = sess.derived_dir
    out = out_dir / "playback.mp4"
    meta = out_dir / "playback.json"
    key = hashlib.sha256("|".join(s["sha256_b64"] for s in segments).encode()).hexdigest()
    old = read_json(meta)
    if out.exists() and old and old.get("key") == key:
        return out
    out_dir.mkdir(parents=True, exist_ok=True)
    w = segments[0]["width"] // 2 * 2
    h = segments[0]["height"] // 2 * 2
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for s in segments:
        cmd += ["-i", str(storage.from_data(s["path"]))]
    chains = [
        f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
        f"setsar=1,fps=30[v{i}]"
        for i in range(len(segments))
    ]
    joined = "".join(f"[v{i}]" for i in range(len(segments)))
    graph = ";".join(chains) + f";{joined}concat=n={len(segments)}:v=1:a=0[v]"
    tmp = out.with_name("playback.tmp.mp4")
    cmd += ["-filter_complex", graph, "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)]
    run(cmd)
    os.replace(tmp, out)
    write_json(meta, {"key": key, "width": w, "height": h})
    return out
