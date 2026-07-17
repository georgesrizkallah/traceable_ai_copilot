"""Occupancy-load estimation for early-stage AEC review.

The values bundled in data/occupancy_profiles.json are demonstration values and
must be replaced with jurisdiction-specific official tables for real deployment.
"""

from __future__ import annotations

import math
from typing import Any


def estimate_room_occupancy(room: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    use = str(room.get("use", "unknown")).lower()
    factors = profile.get("load_factors_m2_per_person", {})
    factor = factors.get(use) or factors.get("default")
    area = room.get("area_m2")
    if area is None or factor in (None, 0):
        return {
            "room_id": room.get("id"),
            "room_use": use,
            "occupant_load": None,
            "load_factor_m2_per_person": factor,
            "method": "missing_area_or_factor",
        }
    load = max(1, math.ceil(float(area) / float(factor)))
    return {
        "room_id": room.get("id"),
        "room_use": use,
        "occupant_load": load,
        "load_factor_m2_per_person": factor,
        "method": "ceil(area_m2 / load_factor)",
    }


def estimate_total_occupancy(design: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    explicit = design.get("occupant_load")
    room_estimates = [estimate_room_occupancy(room, profile) for room in design.get("rooms", [])]
    computed_values = [r["occupant_load"] for r in room_estimates if r.get("occupant_load") is not None]
    computed_total = int(sum(computed_values)) if computed_values else 0
    if explicit not in (None, ""):
        return {
            "occupant_load": int(explicit),
            "source": "explicit_input",
            "computed_occupant_load": computed_total,
            "room_estimates": room_estimates,
        }
    return {
        "occupant_load": computed_total,
        "source": "computed_from_room_areas",
        "computed_occupant_load": computed_total,
        "room_estimates": room_estimates,
    }
