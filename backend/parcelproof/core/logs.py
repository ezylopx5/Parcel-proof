"""JSON-lines logging with case_id and session_id fields. Never log tokens, media URLs or personal data."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key in ("case_id", "session_id", "job_id", "event", "duration_ms", "status"):
            if hasattr(record, key):
                entry[key] = getattr(record, key)
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def setup_logging(name: str, logs_dir: Path, level: int = logging.INFO) -> logging.Logger:
    logs_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("parcelproof")
    if not any(getattr(h, "_pp", False) for h in root.handlers):
        fmt = JsonFormatter()
        for handler in (logging.FileHandler(logs_dir / f"{name}.jsonl"), logging.StreamHandler(sys.stderr)):
            handler.setFormatter(fmt)
            handler._pp = True  # type: ignore[attr-defined]
            root.addHandler(handler)
        root.setLevel(level)
    return logging.getLogger(f"parcelproof.{name}")
