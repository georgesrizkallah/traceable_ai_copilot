"""Geometry-lite spatial kernel for schematic design review."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from math import sqrt
from typing import Any


@dataclass(frozen=True)
class Rect:
    id: str
    x: float
    y: float
    w: float
    h: float
    source: str

    @property
    def area(self) -> float:
        return max(self.w, 0.0) * max(self.h, 0.0)

    @property
    def perimeter(self) -> float:
        return 2.0 * max(self.w, 0.0) + 2.0 * max(self.h, 0.0)

    @property
    def aspect_ratio(self) -> float:
        short = max(min(self.w, self.h), 1e-9)
        return round(max(self.w, self.h) / short, 3)


def _num(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def synthesize_rectangles(design: dict[str, Any]) -> list[Rect]:
    rects: list[Rect] = []
    cursor_x = 0.0
    cursor_y = 0.0
    row_height = 0.0
    total_area = sum(max(_num(r.get("area_m2")), 1.0) for r in design.get("rooms", []))
    max_row_width = max(18.0, sqrt(total_area) * 2.2)
    for idx, room in enumerate(design.get("rooms", [])):
        rid = str(room.get("id", f"ROOM-{idx}"))
        x = room.get("x_m")
        y = room.get("y_m")
        w = room.get("width_m")
        h = room.get("length_m") or room.get("depth_m")
        area = _num(room.get("area_m2"), 12.0)
        if x is not None and y is not None and w is not None and h is not None:
            rect = Rect(rid, _num(x), _num(y), max(_num(w), 0.1), max(_num(h), 0.1), "explicit_geometry")
        else:
            width = max(_num(w, sqrt(max(area, 1.0))), 0.6)
            height = max(area / width, 0.6)
            if cursor_x + width > max_row_width:
                cursor_x = 0.0
                cursor_y += row_height + 1.2
                row_height = 0.0
            rect = Rect(rid, round(cursor_x, 3), round(cursor_y, 3), round(width, 3), round(height, 3), "synthesized_from_area_width")
            cursor_x += width + 1.2
            row_height = max(row_height, height)
        rects.append(rect)
    return rects


def _overlap(a: Rect, b: Rect) -> float:
    dx = max(0.0, min(a.x + a.w, b.x + b.w) - max(a.x, b.x))
    dy = max(0.0, min(a.y + a.h, b.y + b.h) - max(a.y, b.y))
    return round(dx * dy, 6)


def analyze_spatial_kernel(design: dict[str, Any]) -> dict[str, Any]:
    rects = synthesize_rectangles(design)
    overlaps = []
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            area = _overlap(a, b)
            if area > 0:
                overlaps.append({"a": a.id, "b": b.id, "overlap_m2": area})
    room_metrics = []
    for rect in rects:
        room_metrics.append({
            "id": rect.id,
            "area_m2": round(rect.area, 3),
            "perimeter_m": round(rect.perimeter, 3),
            "aspect_ratio": rect.aspect_ratio,
            "geometry_source": rect.source,
            "compactness": round(4 * 3.14159 * rect.area / max(rect.perimeter ** 2, 1e-9), 3),
        })
    gross_bbox_area = 0.0
    if rects:
        min_x = min(r.x for r in rects)
        min_y = min(r.y for r in rects)
        max_x = max(r.x + r.w for r in rects)
        max_y = max(r.y + r.h for r in rects)
        gross_bbox_area = (max_x - min_x) * (max_y - min_y)
    net_area = sum(r.area for r in rects)
    return {
        "project_name": design.get("project", {}).get("name"),
        "kernel_mode": "mixed_explicit_or_synthesized_geometry",
        "room_count": len(rects),
        "rectangles": [asdict(r) for r in rects],
        "room_metrics": room_metrics,
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
        "net_room_area_m2": round(net_area, 3),
        "gross_schematic_bbox_area_m2": round(gross_bbox_area, 3),
        "net_to_bbox_efficiency": round(net_area / gross_bbox_area, 3) if gross_bbox_area else None,
        "quality_flags": [
            flag for flag in [
                "overlapping_schematic_rooms" if overlaps else None,
                "synthesized_geometry_used" if any(r.source.startswith("synthesized") for r in rects) else None,
                "high_aspect_ratio_rooms" if any(m["aspect_ratio"] > 4.0 for m in room_metrics) else None,
            ] if flag
        ],
    }
