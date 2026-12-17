"""Media behind short-lived signed URLs: annotated stills and playback video. The case API mints a URL only
after Cedar allowed ViewCase; the token names the exact file and expires after 5 minutes, so an <img> or
<video> tag can load it without the bearer token, and a leaked URL is short-lived and good for one file."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

from parcelproof.api.errors import ApiError
from parcelproof.core import keys, storage
from parcelproof.core.config import settings
from parcelproof.core.crypto import make_token, read_token

router = APIRouter(prefix="/api/media", tags=["media"])

_FRAME = re.compile(r"^(still-\d{1,6}|s\d{1,3}-\d{7})$")


def media_path(case_id: str, kind: str, ref: str) -> Path | None:
    if kind == "frame" and _FRAME.match(ref):
        return storage.derived_case_dir(case_id) / "annotated" / f"{ref}.jpg"
    if kind == "playback":
        return storage.derived_session_dir(ref) / "playback.mp4"
    return None


def media_url(case_id: str, kind: str, ref: str) -> str:
    token = make_token(keys.token_secret(), {"c": case_id, "k": kind, "r": ref}, settings().media_token_ttl_s, "media")
    return f"/api/media/{token}"


def case_media(case: dict, session_ids: list[str]) -> dict[str, str]:
    """URLs for what exists: the first session's playback and every annotated still."""
    out: dict[str, str] = {}
    for sid in session_ids[:1]:
        p = media_path(case["case_id"], "playback", sid)
        if p and p.is_file():
            out["playback"] = media_url(case["case_id"], "playback", sid)
    ann = storage.derived_case_dir(case["case_id"]) / "annotated"
    if ann.is_dir():
        for f in sorted(ann.glob("*.jpg")):
            if _FRAME.match(f.stem):
                out[f"frame:{f.stem}"] = media_url(case["case_id"], "frame", f.stem)
    return out


@router.get("/{token}", responses={200: {"content": {"image/jpeg": {}, "video/mp4": {}}}})
def get_media(token: str) -> FileResponse:
    payload = read_token(keys.token_secret(), token, "media")
    if not payload:
        raise ApiError(403, "forbidden", "this media link has expired; reload the page")
    try:
        path = media_path(payload["c"], payload["k"], payload["r"])
    except (KeyError, ValueError):
        path = None
    if path is None or not path.is_file():
        raise ApiError(404, "not_found", "media not found")
    kind = "video/mp4" if payload["k"] == "playback" else "image/jpeg"
    return FileResponse(path, media_type=kind, headers={"Cache-Control": "private, max-age=300",
                                                        "X-Content-Type-Options": "nosniff"})
