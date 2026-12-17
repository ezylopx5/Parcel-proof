"""Model providers, picked by environment: DETECTOR=modelhost|stub, VERIFIER=modelhost|stub."""

from __future__ import annotations

from parcelproof.core.config import settings
from parcelproof.providers.base import (
    CropAnswer,
    Detector,
    FlatlayAnswer,
    ModelHostRejected,
    ModelHostUnavailable,
    RawDetection,
    Verifier,
)

__all__ = [
    "CropAnswer", "Detector", "FlatlayAnswer", "ModelHostRejected", "ModelHostUnavailable", "RawDetection",
    "Verifier", "get_detector", "get_verifier",
]


def get_detector() -> Detector:
    name = settings().detector
    if name == "stub":
        from parcelproof.providers.stub import StubDetector

        return StubDetector.from_env()
    if name == "modelhost":
        from parcelproof.providers.modelhost_client import ModelHostDetector

        return ModelHostDetector()
    raise ValueError(f"unknown DETECTOR={name!r} (use modelhost or stub)")


def get_verifier(detector: Detector | None = None) -> Verifier:
    """Shares the detector's model-host client when there is one, so both use the same connection settings."""
    name = settings().verifier
    if name == "stub":
        from parcelproof.providers.stub import StubVerifier

        return StubVerifier.from_env()
    if name == "modelhost":
        from parcelproof.providers.modelhost_client import ModelHostVerifier

        return ModelHostVerifier(getattr(detector, "client", None))
    raise ValueError(f"unknown VERIFIER={name!r} (use modelhost or stub)")
