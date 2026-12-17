"""Provider interfaces. The pipeline depends on these, never on a concrete model or the network."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ModelHostUnavailable(Exception):
    """The Colab model host can't be reached or isn't ready. The job waits and retries; it doesn't fail."""


class ModelHostRejected(Exception):
    """The model host refused the request (bad token, bad input). Retrying won't help."""


@dataclass(frozen=True)
class RawDetection:
    """One detector box, in the pixel coordinates of the image that was sent."""

    label: str
    score: float
    box: tuple[float, float, float, float]


class Detector(Protocol):
    model_id: str

    def detect(
        self, images: list[bytes], prompt: str, box_threshold: float, text_threshold: float
    ) -> list[list[RawDetection]]:
        """Detections per image, in the same order as `images` (JPEG bytes)."""
        ...
