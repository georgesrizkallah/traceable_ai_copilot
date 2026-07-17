"""Floor-plan geometry extractor.

The abstract scopes structured-input ingestion to "floor plans *or* BIM/IFC
metadata". The IFC path lives in ``ifc_extractor``; this module covers the
floor-plan half using plain 2-D vector geometry, so it has no third-party
dependencies and is fully testable offline.

Input contract (a vector floor plan, the kind you would obtain from a DXF/SVG
export or the output of a computer-vision plan-parser):

    {
      "project": {... optional project metadata ...},
      "units": "m",                       # or "mm" / "cm"; defaults to "m"
      "rooms": [
        {"id": "R1", "name": "Office", "use": "office",
         "polygon": [[x, y], [x, y], ...]}   # ordered ring, metres after scaling
      ],
      "doors": [
        {"id": "D1", "segment": [[x, y], [x, y]],
         "is_egress": true, "on_accessible_route": true}   # width derived from segment length
      ],
      "exits": [
        {"id": "EXIT-A", "point": [x, y], "capacity_people": 60}
      ],
      "setbacks": {"front_m": 4.0, ...}     # optional, passed through
    }

The extractor derives, with explicit honesty about each approximation:

* ``area_m2``      -> shoelace polygon area
* ``width_m``      -> minimum-width estimate (min over edge-normal spans of the
                      polygon's rotated bounding extents); a conservative proxy
                      for "narrowest usable dimension", not a medial-axis width.
* door ``width_m`` -> Euclidean length of the door opening segment
* door ``connects``-> the (up to two) rooms whose boundary the door segment
                      touches, plus any exit the segment reaches
* ``adjacency``    -> centroid-to-centroid distance for every pair of rooms
                      sharing a door
* ``egress_paths`` -> straight-line centroid-to-exit distance for occupied rooms
                      (a lower bound on real routed travel distance, flagged as
                      such so the rule engine / reviewer does not over-trust it)

Every derived field that is an approximation is recorded in ``warnings`` so the
downstream traceable report can disclose provenance.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

Point = Sequence[float]
Polygon = Sequence[Point]

_UNIT_TO_METRES = {"m": 1.0, "metre": 1.0, "meter": 1.0, "cm": 0.01, "mm": 0.001}

# A door segment endpoint within this distance (metres) of a room edge counts as
# "touching" that room. Generous enough to absorb drafting/CV noise, tight enough
# not to connect unrelated rooms.
_TOUCH_TOLERANCE_M = 0.35


def _scale(value: float, factor: float) -> float:
    return float(value) * factor


def shoelace_area(polygon: Polygon) -> float:
    """Absolute polygon area via the shoelace formula. Handles any ring order."""
    pts = list(polygon)
    if len(pts) < 3:
        return 0.0
    total = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def centroid(polygon: Polygon) -> tuple[float, float]:
    """Area-weighted polygon centroid (falls back to vertex mean for degenerate rings)."""
    pts = list(polygon)
    if len(pts) < 3:
        if not pts:
            return (0.0, 0.0)
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    cx = cy = a = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1]
        cross = x1 * y2 - x2 * y1
        a += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(a) < 1e-12:
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    a *= 0.5
    return (cx / (6 * a), cy / (6 * a))


def min_width_estimate(polygon: Polygon) -> float:
    """Conservative narrowest-dimension estimate via rotating-calipers over edges.

    For each edge we project all vertices onto the edge normal and take the span
    (the "thickness" of the polygon in that direction); the minimum span across
    all edge directions approximates the narrowest width of a convex-ish room.
    This is a documented proxy, not a true medial-axis clearance width.
    """
    pts = list(polygon)
    if len(pts) < 3:
        return 0.0
    best = math.inf
    for i in range(len(pts)):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1]
        ex, ey = x2 - x1, y2 - y1
        length = math.hypot(ex, ey)
        if length < 1e-9:
            continue
        nx, ny = -ey / length, ex / length  # unit normal to the edge
        projections = [p[0] * nx + p[1] * ny for p in pts]
        span = max(projections) - min(projections)
        best = min(best, span)
    return 0.0 if best is math.inf else round(best, 3)


def _point_to_segment_distance(p: Point, a: Point, b: Point) -> float:
    px, py = p[0], p[1]
    ax, ay = a[0], a[1]
    bx, by = b[0], b[1]
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy)


def _point_near_polygon_boundary(p: Point, polygon: Polygon, tol: float) -> bool:
    pts = list(polygon)
    for i in range(len(pts)):
        if _point_to_segment_distance(p, pts[i], pts[(i + 1) % len(pts)]) <= tol:
            return True
    return False


def _door_touches_room(door_segment: Sequence[Point], polygon: Polygon, tol: float) -> bool:
    """A door touches a room if either endpoint or the midpoint sits on its boundary."""
    a, b = door_segment[0], door_segment[1]
    mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    return any(_point_near_polygon_boundary(pt, polygon, tol) for pt in (a, b, mid))


_OCCUPIABLE_USES = {
    "office",
    "classroom",
    "meeting",
    "assembly",
    "retail",
    "lab",
    "laboratory",
    "habitable",
    "bedroom",
    "kitchen",
    "ward",
}


def _is_occupiable(use: str) -> bool:
    use = (use or "").lower()
    if not use:
        return True
    if use in {"corridor", "circulation", "lobby", "stair", "shaft", "duct", "void"}:
        return False
    return True


def extract_design_from_floorplan(
    plan: dict[str, Any],
    *,
    touch_tolerance_m: float = _TOUCH_TOLERANCE_M,
) -> dict[str, Any]:
    """Convert a vector floor plan into a rule-engine design case.

    Pure-Python, dependency-free, deterministic. Raises ``ValueError`` on
    structurally invalid input so failures are explicit rather than silent.
    """
    if not isinstance(plan, dict):
        raise ValueError("Floor plan must be a JSON object.")

    unit = str(plan.get("units", "m")).lower()
    factor = _UNIT_TO_METRES.get(unit)
    if factor is None:
        raise ValueError(f"Unsupported units '{unit}'. Use one of: {sorted(_UNIT_TO_METRES)}.")

    warnings: list[str] = [
        "Geometry extracted from a 2-D vector floor plan. Areas are exact (shoelace); "
        "room widths are a conservative narrowest-span proxy, not medial-axis clearances.",
        "Egress path lengths are straight-line centroid-to-exit distances (a lower bound "
        "on real routed travel distance) and must be confirmed against a routed path before reliance.",
    ]
    if factor != 1.0:
        warnings.append(f"Input coordinates scaled from '{unit}' to metres (x{factor}).")

    rooms_out: list[dict[str, Any]] = []
    room_polys: dict[str, list[list[float]]] = {}
    room_centroids: dict[str, tuple[float, float]] = {}

    for raw in plan.get("rooms", []):
        rid = str(raw.get("id") or raw.get("name") or f"ROOM-{len(rooms_out) + 1}")
        polygon = [[_scale(p[0], factor), _scale(p[1], factor)] for p in raw.get("polygon", [])]
        if len(polygon) < 3:
            warnings.append(f"Room {rid} has fewer than 3 vertices; area/width left null for manual review.")
            area = None
            width = None
        else:
            area = round(shoelace_area(polygon), 3)
            width = min_width_estimate(polygon)
            room_polys[rid] = polygon
            room_centroids[rid] = centroid(polygon)
        rooms_out.append(
            {
                "id": rid,
                "name": raw.get("name", rid),
                "use": str(raw.get("use", "habitable")).lower(),
                "area_m2": area,
                "width_m": width,
                "length_m": round(area / width, 3) if (area and width) else None,
                "doors": [],  # filled once door connectivity is resolved
                "polygon": polygon if len(polygon) >= 3 else None,
                "source": "floorplan_geometry",
            }
        )
    rooms_by_id = {r["id"]: r for r in rooms_out}

    # Exit anchor points (scaled).
    exit_points: dict[str, tuple[float, float]] = {}
    exits_out: list[dict[str, Any]] = []
    for raw in plan.get("exits", []):
        eid = str(raw.get("id") or f"EXIT-{len(exits_out) + 1}")
        pt = raw.get("point")
        if pt and len(pt) >= 2:
            exit_points[eid] = (_scale(pt[0], factor), _scale(pt[1], factor))
        exits_out.append(
            {
                "id": eid,
                "capacity_people": raw.get("capacity_people"),
                "serves": list(raw.get("serves", [])),
            }
        )

    # Door connectivity from geometry.
    doors_out: list[dict[str, Any]] = []
    for raw in plan.get("doors", []):
        did = str(raw.get("id") or f"DOOR-{len(doors_out) + 1}")
        seg_raw = raw.get("segment")
        if not seg_raw or len(seg_raw) < 2:
            warnings.append(f"Door {did} has no valid segment; width and connectivity left null.")
            doors_out.append(
                {"id": did, "width_m": raw.get("width_m"), "connects": [], "is_egress": bool(raw.get("is_egress", False))}
            )
            continue
        seg = [[_scale(seg_raw[0][0], factor), _scale(seg_raw[0][1], factor)],
               [_scale(seg_raw[1][0], factor), _scale(seg_raw[1][1], factor)]]
        width = round(math.hypot(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1]), 3)

        connects: list[str] = []
        for rid, poly in room_polys.items():
            if _door_touches_room(seg, poly, touch_tolerance_m):
                connects.append(rid)
        # Exit adjacency: a door endpoint near an exit anchor connects to it.
        mid = ((seg[0][0] + seg[1][0]) / 2.0, (seg[0][1] + seg[1][1]) / 2.0)
        for eid, ept in exit_points.items():
            if min(
                math.hypot(seg[0][0] - ept[0], seg[0][1] - ept[1]),
                math.hypot(seg[1][0] - ept[0], seg[1][1] - ept[1]),
                math.hypot(mid[0] - ept[0], mid[1] - ept[1]),
            ) <= max(touch_tolerance_m, 1.0):
                connects.append(eid)

        if not connects:
            warnings.append(f"Door {did} could not be matched to any room/exit boundary within tolerance.")

        door = {
            "id": did,
            "width_m": width,
            "connects": connects,
            "is_egress": bool(raw.get("is_egress", False)),
            "on_accessible_route": bool(raw.get("on_accessible_route", False)),
            "segment": seg,
            "source": "floorplan_geometry",
        }
        doors_out.append(door)
        for rid in connects:
            if rid in rooms_by_id and did not in rooms_by_id[rid]["doors"]:
                rooms_by_id[rid]["doors"].append(did)

    # Adjacency: rooms sharing a door, with centroid-to-centroid distances.
    adjacency: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for door in doors_out:
        room_ends = [rid for rid in door["connects"] if rid in room_centroids]
        for i in range(len(room_ends)):
            for j in range(i + 1, len(room_ends)):
                a, b = sorted((room_ends[i], room_ends[j]))
                if (a, b) in seen_pairs:
                    continue
                seen_pairs.add((a, b))
                ca, cb = room_centroids[a], room_centroids[b]
                adjacency.append(
                    {"from": a, "to": b, "distance_m": round(math.hypot(ca[0] - cb[0], ca[1] - cb[1]), 3),
                     "via_door": door["id"]}
                )

    # Egress paths: straight-line centroid-to-exit for occupiable rooms (lower bound).
    egress_paths: list[dict[str, Any]] = []
    for room in rooms_out:
        rid = room["id"]
        if rid not in room_centroids or not _is_occupiable(room["use"]):
            continue
        cr = room_centroids[rid]
        for eid, ept in exit_points.items():
            egress_paths.append(
                {
                    "from": rid,
                    "to_exit": eid,
                    "distance_m": round(math.hypot(cr[0] - ept[0], cr[1] - ept[1]), 3),
                    "estimate": "straight_line_lower_bound",
                }
            )

    project = dict(plan.get("project", {}))
    project.setdefault("name", "Floor-plan import")
    project.setdefault("building_type", "unknown")
    project.setdefault("code_profile", "DEMO_AEC_STARTUP_PROFILE_V2")
    project.setdefault("source", "floorplan_geometry_extraction")

    return {
        "project": project,
        "rooms": rooms_out,
        "doors": doors_out,
        "corridors": [
            {"id": r["id"], "width_m": r["width_m"]}
            for r in rooms_out
            if r["use"] in {"corridor", "circulation"} and r["width_m"]
        ],
        "adjacency": adjacency,
        "egress_paths": egress_paths,
        "exits": exits_out,
        "setbacks": plan.get("setbacks", {}),
        "occupant_load": plan.get("occupant_load", 0),
        "warnings": warnings,
        "extraction": {
            "method": "floorplan_geometry",
            "units_input": unit,
            "scale_to_metres": factor,
            "touch_tolerance_m": touch_tolerance_m,
            "rooms_extracted": len(rooms_out),
            "doors_extracted": len(doors_out),
            "exits_extracted": len(exits_out),
        },
    }
