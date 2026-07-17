"""Multimodal vision ingestion.

Turns a raster plan (an image, or a scanned/flattened PDF page) into a
structured design case by asking a vision model to read the drawing and return a
room/door schedule. This is the "multimodal" input path that complements the
exact-geometry DXF/vector-PDF parsers.

The architecture principle is unchanged and is the product's whole point:

    the vision model only *proposes* structure; the deterministic rule engine
    still *decides* compliance.

Every value the model returns is tagged ``vision_estimated`` with a confidence
band and the cue it used (a dimension label it could read, or a visual
estimate), so the traceable report discloses that a finding rests on a
vision-derived measurement rather than exact geometry. Without an API key the
module raises ``VisionUnavailable`` and the caller falls back to the honest
"please supply a vector source" behaviour.
"""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

_ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
_DEFAULT_MODEL = "claude-sonnet-4-6"

_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/png",   # re-encoded to PNG before sending
    ".tif": "image/png",
    ".tiff": "image/png",
}

_VISION_SYSTEM = (
    "You are a drafting-aware plan reader inside a building-code review tool. You "
    "are given a single architectural plan/shop-drawing image. Extract a STRUCTURED "
    "SCHEDULE of rooms and doors. You do not assess compliance — another system does "
    "that. Rules:\n"
    "1. Output ONLY a JSON object, no prose, no markdown fences.\n"
    "2. Schema: {\"rooms\":[{\"id\":str,\"name\":str,\"use\":str,"
    "\"area_m2\":number|null,\"width_m\":number|null,\"measurement_basis\":"
    "\"read_from_label\"|\"estimated_from_scale\"|\"unknown\"}],"
    "\"doors\":[{\"id\":str,\"width_m\":number|null,\"is_egress\":bool,"
    "\"measurement_basis\":str}],\"occupant_load\":number|null,"
    "\"overall_confidence\":\"high\"|\"medium\"|\"low\",\"notes\":[str]}.\n"
    "3. 'use' must be a lowercase single word from: office, classroom, corridor, "
    "lobby, retail, lab, kitchen, ward, bedroom, assembly, stair, toilet, habitable.\n"
    "4. Provide a numeric area_m2/width_m ONLY when a dimension or scale lets you. "
    "If you are guessing without any scale cue, set the value to null and say so in "
    "notes. Never invent precise numbers.\n"
    "5. Set measurement_basis honestly per item.\n"
    "6. If the image is not a readable plan, return rooms:[] and explain in notes."
)


class VisionUnavailable(RuntimeError):
    """Raised when vision extraction cannot run (no key) or the model declines."""


@dataclass
class VisionConfig:
    api_key: str | None = None
    model: str = _DEFAULT_MODEL
    max_tokens: int = 1500
    timeout_s: float = 60.0

    def __post_init__(self) -> None:
        self.api_key = self.api_key or os.environ.get("ANTHROPIC_API_KEY")

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)


def _image_bytes_and_media_type(path: str) -> tuple[bytes, str]:
    ext = os.path.splitext(path)[1].lower()
    media = _MEDIA_TYPES.get(ext, "image/png")
    with open(path, "rb") as fh:
        raw = fh.read()
    if ext in {".bmp", ".tif", ".tiff"}:
        # Re-encode exotic formats to PNG so the API accepts them.
        from io import BytesIO

        from PIL import Image

        buf = BytesIO()
        Image.open(BytesIO(raw)).convert("RGB").save(buf, format="PNG")
        raw = buf.getvalue()
        media = "image/png"
    return raw, media


def _call_vision(config: VisionConfig, image_b64: str, media_type: str, user_hint: str) -> str:
    payload = json.dumps({
        "model": config.model,
        "max_tokens": config.max_tokens,
        "system": _VISION_SYSTEM,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_b64}},
                {"type": "text", "text": user_hint},
            ],
        }],
    }).encode("utf-8")
    request = urllib.request.Request(
        _ANTHROPIC_URL, data=payload,
        headers={
            "content-type": "application/json",
            "x-api-key": config.api_key or "",
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=config.timeout_s) as response:
        body = json.loads(response.read().decode("utf-8"))
    text = "".join(b.get("text", "") for b in body.get("content", []) if b.get("type") == "text").strip()
    if not text:
        raise VisionUnavailable("Vision model returned no content.")
    return text


def _parse_schedule(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise VisionUnavailable("Could not parse a JSON schedule from the vision response.")
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise VisionUnavailable("Vision response was not a JSON object.")
    return data


def _schedule_to_design(path: str, schedule: dict[str, Any]) -> dict[str, Any]:
    rooms_in = schedule.get("rooms", []) or []
    doors_in = schedule.get("doors", []) or []
    rooms = []
    for i, r in enumerate(rooms_in):
        rooms.append({
            "id": str(r.get("id") or f"R{i + 1}"),
            "name": str(r.get("name") or r.get("id") or f"Room {i + 1}"),
            "use": str(r.get("use") or "habitable").lower(),
            "area_m2": r.get("area_m2"),
            "width_m": r.get("width_m"),
            "doors": [],
            "source": "vision_estimated",
            "measurement_basis": r.get("measurement_basis", "unknown"),
        })
    doors = []
    for i, d in enumerate(doors_in):
        doors.append({
            "id": str(d.get("id") or f"D{i + 1}"),
            "width_m": d.get("width_m"),
            "connects": [],
            "is_egress": bool(d.get("is_egress", False)),
            "source": "vision_estimated",
            "measurement_basis": d.get("measurement_basis", "unknown"),
        })
    confidence = str(schedule.get("overall_confidence", "low")).lower()
    notes = schedule.get("notes", []) or []
    return {
        "project": {
            "name": os.path.basename(path),
            "building_type": "unknown",
            "code_profile": "DEMO_AEC_STARTUP_PROFILE_V2",
            "jurisdiction": "demo-not-legal",
            "design_stage": "schematic",
            "source": "vision_multimodal_extraction",
        },
        "rooms": rooms,
        "doors": doors,
        "corridors": [],
        "exits": [],
        "occupant_load": schedule.get("occupant_load") or 0,
        "setbacks": {},
        "ingestion": {
            "format": "vision_image",
            "confidence": confidence,
            "model_notes": notes,
            "rooms_detected": len(rooms),
            "doors_detected": len(doors),
            "provenance": "All dimensions are vision-estimated; the rule engine still decides "
                          "compliance. Verify against the source drawing before any reliance.",
            "warnings": [
                "Measurements were read or estimated by a vision model, not computed from exact "
                "geometry. Treat dimensional and egress findings as advisory until confirmed.",
                *([f"model note: {n}" for n in notes]),
            ],
        },
    }


def extract_design_from_image(
    path: str,
    *,
    config: VisionConfig | None = None,
    user_hint: str | None = None,
) -> dict[str, Any]:
    """Extract a structured design case from a plan image via the vision API.

    Raises ``VisionUnavailable`` when no API key is configured or the model
    cannot produce a usable schedule, so callers can fall back gracefully.
    """
    cfg = config or VisionConfig()
    if not cfg.enabled:
        raise VisionUnavailable(
            "Vision extraction needs ANTHROPIC_API_KEY. Without it, re-export the drawing as "
            "DXF, vector PDF, or IFC, or supply a structured room schedule."
        )
    raw, media = _image_bytes_and_media_type(path)
    image_b64 = base64.b64encode(raw).decode("ascii")
    hint = user_hint or (
        "Read this architectural plan and extract the room and door schedule as specified. "
        "Prefer dimensions printed on the drawing; mark anything estimated."
    )
    try:
        text = _call_vision(cfg, image_b64, media, hint)
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise VisionUnavailable(f"Vision request failed: {type(exc).__name__}: {exc}") from exc
    schedule = _parse_schedule(text)
    design = _schedule_to_design(path, schedule)
    if not design["rooms"]:
        design["ingestion"]["warnings"].insert(
            0, "Vision model did not identify any rooms in the image."
        )
    return design


def rasterize_pdf_page(pdf_path: str, page_number: int = 1, dpi: int = 200) -> str:
    """Render one PDF page to a temporary PNG and return its path (for scanned PDFs)."""
    from pdf2image import convert_from_path

    images = convert_from_path(pdf_path, dpi=dpi, first_page=page_number, last_page=page_number)
    if not images:
        raise VisionUnavailable(f"Could not rasterize page {page_number} of {pdf_path}.")
    import tempfile

    out = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    images[0].save(out.name, "PNG")
    return out.name
