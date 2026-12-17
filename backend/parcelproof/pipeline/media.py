"""ffprobe and ffmpeg helpers."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


class MediaError(RuntimeError):
    pass


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise MediaError(f"{tool} is not installed (brew install ffmpeg)")


def run(cmd: list[str], timeout_s: float = 600) -> str:
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, check=False)
    if out.returncode != 0:
        raise MediaError(f"{cmd[0]} failed: {out.stderr.strip()[-400:]}")
    return out.stdout


def probe(path: Path) -> dict[str, Any]:
    """Codec, display size (rotation applied) and duration of the first video stream.

    MediaRecorder WebM files have no duration in the header, so the last packet's end time is the fallback.
    """
    info = json.loads(run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height:stream_side_data=rotation:stream_tags=rotate:format=duration",
        "-of", "json", str(path),
    ]))
    streams = info.get("streams") or []
    if not streams:
        raise MediaError(f"no video stream in {path.name}")
    s = streams[0]
    width, height = int(s["width"]), int(s["height"])
    rotation = 0
    for sd in s.get("side_data_list", []) or []:
        if "rotation" in sd:
            rotation = int(float(sd["rotation"]))
    rotation = rotation or int(float((s.get("tags") or {}).get("rotate", 0)))
    if abs(rotation) % 180 == 90:
        width, height = height, width
    duration = (info.get("format") or {}).get("duration")
    try:
        duration_s = float(duration)
    except (TypeError, ValueError):
        duration_s = _duration_from_packets(path)
    return {"codec": s.get("codec_name"), "width": width, "height": height, "duration_s": duration_s}


def _duration_from_packets(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0", str(path)])
    end = 0.0
    for line in out.splitlines():
        parts = [p for p in line.split(",") if p and p != "N/A"]
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            continue
        if vals:
            end = max(end, sum(vals[:2]))
    return end
