"""Verifier prompts and output parsing. Prompts live with the pipeline, not on the model host, so they are
versioned with the rules; PROMPT_VERSION goes into the verifier cache key and the report.

Both prompts ask the model to name what it sees *before* answering. Asked directly "is this a SIM ejector
tool?", qwen3-vl:8b-instruct answered `unsure` about a clearly visible phone (its reason said "no SIM tool
visible"); naming the object first turned that into a clear `no`, and still gave `yes` when asked whether
the same crop was a smartphone (tested on the Colab L4, 17 Dec).

Both prompts say a picture of the item is not the item. On real unboxings (18 Dec), the verifier confirmed
"blackhead remover" and "electric drill" on the product photos printed on their own boxes. A missing item
whose picture is on the box would then look observed, and an honest "missing" claim would look contradicted.

Any output that isn't valid JSON with a known answer becomes `unsure`, so a model failure can only ever
make an item inconclusive.
"""

from __future__ import annotations

import json
from typing import Any

from parcelproof.providers.base import VERIFIER_ANSWERS, CropAnswer, FlatlayAnswer, ProductAnswer

PROMPT_VERSION = "v3-real-object"
PRODUCT_PROMPT_VERSION = "p1-name-first"

CROP_SYSTEM = (
    "You check one crop from a parcel unboxing photo. Answer only from what is visible. "
    "First name the main object in the crop. Then answer: yes if it clearly is the expected item, "
    "no if it is clearly a different object, unsure only if the crop is too unclear to tell. "
    "A picture, drawing or photo of the item printed on a box, bag, paper or screen is not the item: answer no."
)

CROP_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "object_seen": {"type": "string"},
        "answer": {"type": "string", "enum": list(VERIFIER_ANSWERS)},
        "reason": {"type": "string"},
    },
    "required": ["object_seen", "answer", "reason"],
}

FLATLAY_SYSTEM = (
    "You check a photo of a parcel's contents laid out on a table. Answer only from what is visible. "
    "First list every separate object you can see. Then, for each expected item, answer yes if it is clearly "
    "visible, no if you are confident it is not in the photo, unsure if you cannot tell (too small, hidden, "
    "cut off or unclear). Count only real objects: a picture of an item printed on a box, bag, paper or "
    "screen does not count."
)


def describe(item: dict[str, Any]) -> str:
    desc = item.get("description")
    return f"{item['name']} ({desc})" if desc else item["name"]


def crop_messages(item: dict[str, Any], image_b64: str) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": CROP_SYSTEM},
        {"role": "user", "content": f"Expected item: {describe(item)}. Reason under 15 words.", "images": [image_b64]},
    ]


def flatlay_schema(items: list[dict[str, Any]]) -> dict[str, Any]:
    ids = [i["item_id"] for i in items]
    return {
        "type": "object",
        "properties": {
            "objects_seen": {"type": "array", "items": {"type": "string"}},
            "items": {
                "type": "object",
                "properties": {i: {"type": "string", "enum": list(VERIFIER_ANSWERS)} for i in ids},
                "required": ids,
            },
        },
        "required": ["objects_seen", "items"],
    }


def flatlay_messages(items: list[dict[str, Any]], image_b64: str) -> list[dict[str, Any]]:
    listing = "\n".join(f"- {i['item_id']}: {describe(i)}" for i in items)
    return [
        {"role": "system", "content": FLATLAY_SYSTEM},
        {"role": "user", "content": f"Expected items (answer with these ids):\n{listing}", "images": [image_b64]},
    ]


def parse_crop(text: str) -> CropAnswer:
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return CropAnswer("unsure", error="invalid_json")
    if not isinstance(data, dict):
        return CropAnswer("unsure", error="invalid_json")
    answer = str(data.get("answer", "")).strip().lower()
    if answer not in VERIFIER_ANSWERS:
        return CropAnswer("unsure", error="invalid_answer")
    return CropAnswer(answer, str(data.get("object_seen", ""))[:120], str(data.get("reason", ""))[:200])


def parse_flatlay(text: str, items: list[dict[str, Any]]) -> FlatlayAnswer:
    """Unknown item ids are ignored; expected items the model left out count as unsure."""
    ids = [i["item_id"] for i in items]
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return FlatlayAnswer({i: "unsure" for i in ids}, error="invalid_json")
    if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
        return FlatlayAnswer({i: "unsure" for i in ids}, error="invalid_json")
    got = data["items"]
    answers = {}
    for i in ids:
        a = str(got.get(i, "")).strip().lower()
        answers[i] = a if a in VERIFIER_ANSWERS else "unsure"
    seen = data.get("objects_seen") if isinstance(data.get("objects_seen"), list) else []
    return FlatlayAnswer(answers, tuple(str(s)[:80] for s in seen[:30]))


# ---------------------------------------------------------------- main-product check (P1)

PRODUCT_SYSTEM = (
    "You check whether the main product in a parcel unboxing photo is the product the customer ordered. "
    "Answer only from what is visible. First describe the main product you see and copy any brand name or "
    "model number printed on it or its box. Then answer: yes if it clearly is the listed product, no if it is "
    "clearly a different product (say what differs), unsure if you can't tell."
)

PRODUCT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "product_seen": {"type": "string"},
        "text_seen": {"type": "string"},
        "same_product": {"type": "string", "enum": list(VERIFIER_ANSWERS)},
        "reason": {"type": "string"},
    },
    "required": ["product_seen", "text_seen", "same_product", "reason"],
}


def describe_product(product: dict[str, Any]) -> str:
    model = product.get("model_number")
    return f"{product['title']} (model {model})" if model else product["title"]


def product_messages(product: dict[str, Any], image_b64: str) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": PRODUCT_SYSTEM},
        {"role": "user", "content": f"Listed product: {describe_product(product)}. Reason under 20 words.",
         "images": [image_b64]},
    ]


def parse_product(text: str) -> ProductAnswer:
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return ProductAnswer("unsure", error="invalid_json")
    if not isinstance(data, dict):
        return ProductAnswer("unsure", error="invalid_json")
    answer = str(data.get("same_product", "")).strip().lower()
    if answer not in VERIFIER_ANSWERS:
        return ProductAnswer("unsure", error="invalid_answer")
    return ProductAnswer(answer, str(data.get("product_seen", ""))[:120], str(data.get("text_seen", ""))[:120],
                         str(data.get("reason", ""))[:200])
