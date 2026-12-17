"""Stub providers for tests and for running the pipeline without the model host.

StubDetector answers from a table: phrase -> box fraction [x0, y0, x1, y1] and score. A phrase is only
"seen" in images whose index is in `visible_in` (default: every image), so tests can script which frames
show which items. With no table it sees nothing.
"""

from __future__ import annotations

import io
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from parcelproof.providers.base import RawDetection


@dataclass
class StubHit:
    box_frac: tuple[float, float, float, float] = (0.3, 0.3, 0.5, 0.5)
    score: float = 0.6
    visible_in: set[int] | None = None


@dataclass
class StubDetector:
    hits: dict[str, StubHit] = field(default_factory=dict)
    model_id: str = "stub-detector"
    calls: int = 0

    @classmethod
    def from_env(cls) -> StubDetector:
        """STUB_DETECTIONS may point to a JSON file: {"phrase": {"box_frac": [...], "score": 0.6}}."""
        path = os.environ.get("STUB_DETECTIONS")
        if not path:
            return cls()
        raw = json.loads(Path(path).read_text())
        return cls({k: StubHit(tuple(v.get("box_frac", (0.3, 0.3, 0.5, 0.5))), v.get("score", 0.6)) for k, v in raw.items()})

    def detect(
        self, images: list[bytes], prompt: str, box_threshold: float, text_threshold: float
    ) -> list[list[RawDetection]]:
        self.calls += 1
        phrases = [p.strip() for p in prompt.split(".") if p.strip()]
        out: list[list[RawDetection]] = []
        for i, data in enumerate(images):
            w, h = Image.open(io.BytesIO(data)).size
            found = []
            for phrase in phrases:
                hit = self.hits.get(phrase)
                if hit is None or hit.score < box_threshold:
                    continue
                if hit.visible_in is not None and i not in hit.visible_in:
                    continue
                x0, y0, x1, y1 = hit.box_frac
                found.append(RawDetection(phrase, hit.score, (x0 * w, y0 * h, x1 * w, y1 * h)))
            out.append(found)
        return out
