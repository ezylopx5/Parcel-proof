"""Runtime settings (environment / .env) and pipeline thresholds (config/pipeline.yaml)."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
PIPELINE_VERSION = "0.3.0"


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader: KEY=VALUE lines, # comments. Real environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    secrets_dir: Path
    pipeline_config_path: Path
    policies_path: Path
    model_host_url: str
    model_host_token: str
    detector: str
    verifier: str
    agent: str
    cors_origins: list[str] = field(default_factory=list)
    public_url: str = "http://localhost:3000"
    auth_token_ttl_s: int = 12 * 3600
    media_token_ttl_s: int = 300

    @property
    def db_path(self) -> Path:
        return self.data_dir / "parcelproof.db"

    @property
    def evidence_dir(self) -> Path:
        return self.data_dir / "evidence"

    @property
    def derived_dir(self) -> Path:
        return self.data_dir / "derived"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"


def load_settings() -> Settings:
    _load_dotenv(REPO_ROOT / ".env")
    env = os.environ
    return Settings(
        data_dir=Path(env.get("PP_DATA_DIR", REPO_ROOT / "data")).expanduser().resolve(),
        secrets_dir=Path(env.get("PP_SECRETS_DIR", "~/.parcelproof")).expanduser().resolve(),
        pipeline_config_path=Path(env.get("PP_PIPELINE_CONFIG", REPO_ROOT / "config" / "pipeline.yaml")),
        policies_path=Path(env.get("PP_POLICIES", REPO_ROOT / "policies" / "parcelproof.cedar")),
        model_host_url=env.get("MODEL_HOST_URL", "").rstrip("/"),
        model_host_token=env.get("MODEL_HOST_TOKEN", ""),
        detector=env.get("DETECTOR", "modelhost"),
        verifier=env.get("VERIFIER", "modelhost"),
        agent=env.get("AGENT", "strands"),
        cors_origins=[o for o in env.get("PP_CORS_ORIGINS", "http://localhost:3000").split(",") if o],
        public_url=env.get("PP_PUBLIC_URL", "http://localhost:3000").rstrip("/"),
    )


@lru_cache(maxsize=1)
def settings() -> Settings:
    return load_settings()


@dataclass(frozen=True)
class PipelineConfig:
    raw: dict[str, Any]
    sha256: str

    def section(self, name: str) -> dict[str, Any]:
        return dict(self.raw.get(name, {}))


def load_pipeline_config(path: Path | None = None) -> PipelineConfig:
    p = path or settings().pipeline_config_path
    data = p.read_bytes()
    return PipelineConfig(raw=yaml.safe_load(data) or {}, sha256=hashlib.sha256(data).hexdigest())
