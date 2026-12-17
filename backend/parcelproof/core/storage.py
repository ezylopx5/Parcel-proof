"""Evidence and derived file paths, plus write-once writes for evidence."""

from __future__ import annotations

import os
import re
from pathlib import Path

from parcelproof.core.config import settings

_SAFE_ID = re.compile(r"^[0-9A-Z]{26}$")  # ULIDs only; never a client-chosen name


class WriteOnceError(FileExistsError):
    pass


def _check_id(value: str) -> str:
    if not _SAFE_ID.match(value):
        raise ValueError(f"unsafe id: {value!r}")
    return value


def session_dir(session_id: str, base: Path | None = None) -> Path:
    return (base or settings().evidence_dir) / "sessions" / _check_id(session_id)


def chunk_path(session_id: str, seq: int, ext: str, base: Path | None = None) -> Path:
    if ext not in {"mp4", "webm", "jpg"}:
        raise ValueError(f"bad chunk extension: {ext}")
    return session_dir(session_id, base) / "chunks" / f"{seq:06d}.{ext}"


def case_dir(case_id: str, base: Path | None = None) -> Path:
    return (base or settings().evidence_dir) / "cases" / _check_id(case_id)


def derived_session_dir(session_id: str, base: Path | None = None) -> Path:
    return (base or settings().derived_dir) / "sessions" / _check_id(session_id)


def derived_case_dir(case_id: str, base: Path | None = None) -> Path:
    return (base or settings().derived_dir) / "cases" / _check_id(case_id)


def write_once(path: Path, data: bytes) -> None:
    """Exclusive create, fsync, then read-only. Raises WriteOnceError if the file already exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    except FileExistsError as exc:
        raise WriteOnceError(str(path)) from exc
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        path.unlink(missing_ok=True)  # a partial file must never look like evidence
        raise


def relative_to_data(path: Path) -> str:
    """Paths stored in the DB are relative to the data dir, so the data dir can move."""
    return str(path.resolve().relative_to(settings().data_dir))


def from_data(rel: str) -> Path:
    p = (settings().data_dir / rel).resolve()
    if settings().data_dir not in p.parents:
        raise ValueError("path escapes the data dir")
    return p
