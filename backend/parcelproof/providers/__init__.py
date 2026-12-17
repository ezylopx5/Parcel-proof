"""Model providers, picked by environment: DETECTOR=modelhost|stub (VERIFIER arrives in M3)."""

from __future__ import annotations

from parcelproof.core.config import settings
from parcelproof.providers.base import Detector, ModelHostRejected, ModelHostUnavailable, RawDetection

__all__ = ["Detector", "ModelHostRejected", "ModelHostUnavailable", "RawDetection", "get_detector"]


def get_detector() -> Detector:
    name = settings().detector
    if name == "stub":
        from parcelproof.providers.stub import StubDetector

        return StubDetector.from_env()
    if name == "modelhost":
        from parcelproof.providers.modelhost_client import ModelHostDetector

        return ModelHostDetector()
    raise ValueError(f"unknown DETECTOR={name!r} (use modelhost or stub)")
