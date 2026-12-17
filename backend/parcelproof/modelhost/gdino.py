"""Grounding DINO wrapper for the model host (runs on the Colab GPU)."""

from __future__ import annotations

import threading
import time

import torch
from PIL import Image
from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor


class GroundingDino:
    def __init__(self, model_id: str, device: str | None = None) -> None:
        self.model_id = model_id
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.processor = AutoProcessor.from_pretrained(model_id)
        self.model = AutoModelForZeroShotObjectDetection.from_pretrained(model_id).to(self.device).eval()
        self._lock = threading.Lock()  # one GPU, one batch at a time

    def detect(
        self, images: list[Image.Image], prompt: str, box_threshold: float, text_threshold: float
    ) -> tuple[list[list[dict]], int]:
        """Returns, per image, raw detections {label, score, box:[x0,y0,x1,y1]} in pixel coordinates."""
        started = time.perf_counter()
        out: list[list[dict]] = []
        with self._lock, torch.inference_mode():
            for image in images:
                inputs = self.processor(images=image, text=prompt, return_tensors="pt").to(self.device)
                outputs = self.model(**inputs)
                post = self.processor.post_process_grounded_object_detection(
                    outputs,
                    inputs.input_ids,
                    threshold=box_threshold,
                    text_threshold=text_threshold,
                    target_sizes=[image.size[::-1]],
                )[0]
                labels = post.get("text_labels", post.get("labels"))
                out.append(
                    [
                        {
                            "label": str(label),
                            "score": round(float(score), 4),
                            "box": [round(float(v), 1) for v in box],
                        }
                        for label, score, box in zip(labels, post["scores"], post["boxes"], strict=False)
                    ]
                )
        return out, int((time.perf_counter() - started) * 1000)
