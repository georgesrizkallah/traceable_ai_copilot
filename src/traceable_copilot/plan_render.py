"""Plan rendering with finding overlay.

Produces an annotated plan image from a reviewed design so a user can *see*
where the problems are. Two modes:

* **Geometry mode** — when rooms carry polygons (DXF / vector-PDF / floor-plan
  ingestion), draw the true plan and shade each room/door by the severity of its
  worst finding.
* **Schematic mode** — when only a schedule exists (vision / IFC), lay the rooms
  out as area-proportional cards so every input type still gets a visual.

Pure Pillow, no heavy plotting dependency, so it packages into the executable.
"""

from __future__ import annotations

import math
from typing import Any

from PIL import Image, ImageDraw, ImageFont

INK = (31, 41, 51)
GRID = (210, 218, 226)
SEV_FILL = {
    "fail": (253, 236, 234),
    "warning": (255, 246, 224),
    "info": (233, 246, 238),
    "pass": (240, 244, 248),
}
SEV_LINE = {
    "fail": (192, 57, 43),
    "warning": (201, 138, 0),
    "info": (45, 125, 70),
    "pass": (160, 174, 188),
}
_SEV_RANK = {"pass": 0, "info": 1, "warning": 2, "fail": 3}


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("DejaVuSans.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def worst_severity_by_element(findings: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    """Map (element_type, element_id) -> worst finding status."""
    worst: dict[tuple[str, str], str] = {}
    for f in findings:
        el = f.get("element", {})
        key = (str(el.get("type", "")), str(el.get("id", "")))
        status = f.get("status", "info")
        if _SEV_RANK.get(status, 0) >= _SEV_RANK.get(worst.get(key, "pass"), 0):
            worst[key] = status
    return worst


def _room_severity(room: dict[str, Any], worst: dict[tuple[str, str], str]) -> str:
    candidates = [worst.get(("room", room["id"]), "pass"),
                  worst.get(("space", room["id"]), "pass")]
    return max(candidates, key=lambda s: _SEV_RANK.get(s, 0))


def _draw_legend(draw: ImageDraw.ImageDraw, x: int, y: int, font) -> None:
    draw.text((x, y), "Severity:", fill=INK, font=font)
    x += 70
    for sev in ("fail", "warning", "info", "pass"):
        draw.rectangle([x, y, x + 14, y + 14], fill=SEV_FILL[sev], outline=SEV_LINE[sev], width=2)
        draw.text((x + 20, y), sev, fill=INK, font=font)
        x += 86


def render_plan(
    design: dict[str, Any],
    findings: list[dict[str, Any]],
    out_path: str,
    *,
    size: tuple[int, int] = (980, 680),
) -> str:
    rooms = design.get("rooms", [])
    has_geometry = any(r.get("polygon") for r in rooms) or bool(design.get("doors") and
                                                                any("segment" in d for d in design.get("doors", [])))
    worst = worst_severity_by_element(findings)
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    title_font, label_font, small_font = _font(20), _font(13), _font(11)

    draw.text((20, 14), f"Plan view — {design.get('project', {}).get('name', 'design')}", fill=INK, font=title_font)
    _draw_legend(draw, 20, size[1] - 28, small_font)

    pad = 60
    top = 50
    area_w, area_h = size[0] - 2 * pad, size[1] - top - 60

    if has_geometry and any(r.get("polygon") for r in rooms):
        _render_geometry(draw, design, rooms, worst, pad, top, area_w, area_h, label_font, small_font)
    else:
        _render_schematic(draw, rooms, worst, pad, top, area_w, area_h, label_font, small_font)

    img.save(out_path, "PNG")
    return out_path


def _render_geometry(draw, design, rooms, worst, pad, top, area_w, area_h, label_font, small_font) -> None:
    polys = [(r, r["polygon"]) for r in rooms if r.get("polygon")]
    xs = [p[0] for _, poly in polys for p in poly]
    ys = [p[1] for _, poly in polys for p in poly]
    if not xs:
        return
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    span_x = (maxx - minx) or 1.0
    span_y = (maxy - miny) or 1.0
    scale = min(area_w / span_x, area_h / span_y)
    ox = pad + (area_w - span_x * scale) / 2
    oy = top + (area_h - span_y * scale) / 2

    def tx(x: float) -> float:
        return ox + (x - minx) * scale

    def ty(y: float) -> float:
        return oy + (maxy - y) * scale  # flip y so plan reads correctly

    for room, poly in polys:
        sev = _room_severity(room, worst)
        pts = [(tx(x), ty(y)) for x, y in poly]
        draw.polygon(pts, fill=SEV_FILL[sev], outline=SEV_LINE[sev])
        # outline thickness for emphasis
        for i in range(len(pts)):
            draw.line([pts[i], pts[(i + 1) % len(pts)]], fill=SEV_LINE[sev], width=3 if sev == "fail" else 2)
        cx = sum(px for px, _ in pts) / len(pts)
        cy = sum(py for _, py in pts) / len(pts)
        label = room.get("name", room["id"])
        area = room.get("area_m2")
        sub = f"{area:.1f} m²" if isinstance(area, (int, float)) else ""
        draw.text((cx, cy - 8), str(label)[:18], fill=INK, font=label_font, anchor="mm")
        if sub:
            draw.text((cx, cy + 8), sub, fill=(90, 107, 123), font=small_font, anchor="mm")

    for door in design.get("doors", []):
        seg = door.get("segment")
        if not seg or len(seg) < 2:
            continue
        sev = worst.get(("door", door["id"]), "pass")
        draw.line([(tx(seg[0][0]), ty(seg[0][1])), (tx(seg[1][0]), ty(seg[1][1]))],
                  fill=SEV_LINE[sev], width=5 if sev == "fail" else 3)


def _render_schematic(draw, rooms, worst, pad, top, area_w, area_h, label_font, small_font) -> None:
    draw.text((pad, top - 22),
              "Schematic layout (no exact geometry in source — boxes are area-proportional)",
              fill=(90, 107, 123), font=small_font)
    if not rooms:
        draw.text((pad, top + 30), "No rooms were extracted from this drawing.", fill=INK, font=label_font)
        return
    cols = max(1, min(4, math.ceil(math.sqrt(len(rooms)))))
    rows = math.ceil(len(rooms) / cols)
    cell_w = area_w / cols
    cell_h = area_h / rows
    for idx, room in enumerate(rooms):
        r, c = divmod(idx, cols)
        cx0 = pad + c * cell_w
        cy0 = top + 14 + r * cell_h
        area = room.get("area_m2")
        frac = 0.55
        if isinstance(area, (int, float)) and area > 0:
            frac = max(0.4, min(0.92, math.sqrt(area) / 8))
        bw, bh = cell_w * frac, cell_h * frac
        bx0 = cx0 + (cell_w - bw) / 2
        by0 = cy0 + (cell_h - bh) / 2
        sev = _room_severity(room, worst)
        draw.rectangle([bx0, by0, bx0 + bw, by0 + bh], fill=SEV_FILL[sev],
                       outline=SEV_LINE[sev], width=3 if sev == "fail" else 2)
        midx, midy = bx0 + bw / 2, by0 + bh / 2
        draw.text((midx, midy - 10), str(room.get("name", room["id"]))[:18], fill=INK, font=label_font, anchor="mm")
        draw.text((midx, midy + 8), room.get("use", ""), fill=(90, 107, 123), font=small_font, anchor="mm")
        if isinstance(area, (int, float)):
            draw.text((midx, midy + 24), f"{area:.1f} m²", fill=(90, 107, 123), font=small_font, anchor="mm")
