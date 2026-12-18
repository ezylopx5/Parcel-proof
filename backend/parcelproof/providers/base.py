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


VERIFIER_ANSWERS = ("yes", "no", "unsure")


@dataclass(frozen=True)
class CropAnswer:
    """The verifier's answer about one crop. `error` is set when the answer is a fallback `unsure`
    (timeout, invalid output), and such answers are never cached."""

    answer: str
    object_seen: str = ""
    reason: str = ""
    error: str | None = None


@dataclass(frozen=True)
class FlatlayAnswer:
    """Per expected item: yes, no or unsure for the whole flat-lay still, plus what the model saw."""

    answers: dict[str, str]
    objects_seen: tuple[str, ...] = ()
    error: str | None = None


@dataclass(frozen=True)
class ProductAnswer:
    """Is the main product the one the listing names? `text_seen` is any brand or model text the model read."""

    answer: str
    product_seen: str = ""
    text_seen: str = ""
    reason: str = ""
    error: str | None = None


class Verifier(Protocol):
    model_id: str

    def check_crop(self, crop_jpeg: bytes, item: dict) -> CropAnswer:
        """Is this crop the expected catalog item?"""
        ...

    def check_flatlay(self, still_jpeg: bytes, items: list[dict]) -> FlatlayAnswer:
        """Which of the expected items are visible in the flat-lay still?"""
        ...

    def check_product(self, image_jpeg: bytes, product: dict) -> ProductAnswer:
        """Is the main product in the image the listed one (title, model number)? (P1)"""
        ...
