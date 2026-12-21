"""Stage 2: a vision model describes one board crop with the fixed choices in attributes.py.

Model: GPT-6.3 Astra through the OpenAI Responses API. The answer is forced into a strict JSON
schema built from ATTRIBUTES, so every field is always present and always one of our choices:
no prose to parse, and answers can be scored against hand labels and fed to the rules directly.

The model describes; it never decides legality. worker/pipeline/rules.py does that.
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass

import cv2
import numpy as np
from openai import OpenAI

from worker.pipeline.attributes import ATTRIBUTES

MODEL = os.environ.get("CLASSIFY_MODEL", "gpt-6.3-astra")
BOX_COLOR = (0, 0, 255)  # BGR red: the same box users see on the map

PROMPT = """You are auditing roadside displays in Lebanon from dashcam photos.
The red box marks ONE object found by a detector. Describe only that object; use the
surroundings only to tell what it is attached to and where it stands.
Answer every question with exactly one of the allowed choices. Prefer "unsure" or
"unreadable" over guessing. In "reason", say in one short sentence what you see.

Questions and choices:
""" + "\n".join(
    f"- {k}: {a['question']} " + "; ".join(f"{c} = {d}" for c, d in a["choices"].items())
    for k, a in ATTRIBUTES.items()
)

SCHEMA = {
    "type": "object",
    "properties": {
        **{k: {"type": "string", "enum": list(a["choices"])} for k, a in ATTRIBUTES.items()},
        "reason": {"type": "string"},
    },
    "required": [*ATTRIBUTES, "reason"],
    "additionalProperties": False,
}


@dataclass
class Result:
    attributes: dict[str, str]  # attribute -> chosen value, plus "reason"
    model: str
    input_tokens: int
    output_tokens: int


def draw_box(img: np.ndarray, box: tuple[float, float, float, float] | None) -> np.ndarray:
    """Copy of img with the detection box (x1, y1, x2, y2 in img pixels) drawn on it."""
    out = img.copy()
    if box is not None:
        x1, y1, x2, y2 = (int(round(v)) for v in box)
        t = max(2, round(min(img.shape[:2]) / 250))
        cv2.rectangle(out, (x1, y1), (x2, y2), BOX_COLOR, t)
    return out


def classify(img: np.ndarray, client: OpenAI | None = None, max_side: int = 1024) -> Result:
    """Describe the boxed object in img (a BGR image that already has the box drawn)."""
    client = client or OpenAI()
    data_url = _data_url(img, max_side)  # bigger images cost more tokens, not more accuracy here

    resp = client.responses.create(
        model=MODEL,
        reasoning={"effort": "low"},  # fixed-choice description: thinking longer mostly costs more
        input=[{
            "role": "user",
            "content": [
                {"type": "input_text", "text": PROMPT},
                {"type": "input_image", "image_url": data_url},
            ],
        }],
        text={"format": {"type": "json_schema", "name": "board", "schema": SCHEMA, "strict": True}},
    )
    return Result(json.loads(resp.output_text), resp.model, resp.usage.input_tokens, resp.usage.output_tokens)


SAME_PROMPT = """Two dashcam photos from different drives along the same street in Lebanon. In each,
a red box marks one roadside display. Is the boxed object in photo A the SAME physical structure as
the boxed object in photo B? The poster or ad on it may have changed between drives: judge the
structure (pole, frame, shape, mounting, surroundings), not the ad. Answer "unsure" if you can't tell.
In "reason", say in one short sentence what decided it."""

SAME_SCHEMA = {
    "type": "object",
    "properties": {"same": {"type": "string", "enum": ["yes", "no", "unsure"]}, "reason": {"type": "string"}},
    "required": ["same", "reason"],
    "additionalProperties": False,
}


def _data_url(img: np.ndarray, max_side: int) -> str:
    h, w = img.shape[:2]
    s = min(1.0, max_side / max(h, w))
    if s < 1:
        img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError("could not encode image")
    return "data:image/jpeg;base64," + base64.b64encode(jpg.tobytes()).decode()


def same_board(a: np.ndarray, b: np.ndarray, client: OpenAI | None = None, max_side: int = 768) -> dict:
    """Tiebreak for close matching calls: {"same": yes|no|unsure, "reason"} for two boxed crops."""
    client = client or OpenAI()
    resp = client.responses.create(
        model=MODEL,
        reasoning={"effort": "low"},
        input=[{
            "role": "user",
            "content": [
                {"type": "input_text", "text": SAME_PROMPT},
                {"type": "input_text", "text": "Photo A:"},
                {"type": "input_image", "image_url": _data_url(a, max_side)},
                {"type": "input_text", "text": "Photo B:"},
                {"type": "input_image", "image_url": _data_url(b, max_side)},
            ],
        }],
        text={"format": {"type": "json_schema", "name": "same", "schema": SAME_SCHEMA, "strict": True}},
    )
    return json.loads(resp.output_text)
