"""Building-level features for the multi-discipline learned model.

Aggregates a whole design (rooms + project systems) into a fixed numeric vector
so a model can predict multi-discipline review outcomes (fire / MEP / plumbing /
accessibility / environmental) the same way the structural model predicts
detailing failures. Same extractor for train and serve.
"""

from __future__ import annotations

from statistics import mean
from typing import Any

from .typologies import TYPOLOGY_NAMES, typology_index

BUILDING_FEATURE_NAMES: list[str] = [
    "total_area_m2", "num_storeys", "n_rooms", "total_occupants",
    "max_occupant_density", "mean_glazing_fraction", "min_glazing_fraction",
    "mean_lighting_power_density", "max_lighting_power_density",
    "mean_vent_per_m2", "min_corridor_width_m", "max_compartment_area_m2",
    "sprinklered", "extinguisher_per_1000m2", "panel_kva_per_kw_est",
    "wc_per_occupant", "accessible_wc", "n_ramps", "min_door_width_m",
    "typology_index",
]


def _systems(design: dict[str, Any]) -> dict[str, Any]:
    return design.get("systems", design.get("project", {}).get("systems", {})) or {}


def building_to_features(design: dict[str, Any]) -> dict[str, float]:
    rooms = design.get("rooms", []) or []
    sysd = _systems(design)
    proj = design.get("project", {})

    areas = [(r.get("area_m2") or 0) for r in rooms]
    total_area = sum(areas)
    occ = sum((r.get("occupants") or 0) for r in rooms)
    densities = [((r.get("occupants") or 0) / (r.get("area_m2") or 1))
                 for r in rooms if r.get("occupants")]
    glz = [((r.get("glazing_area_m2") or 0) / (r.get("area_m2") or 1))
           for r in rooms if r.get("glazing_area_m2") is not None and r.get("area_m2")]
    lpd = [((r.get("lighting_power_w") or 0) / (r.get("area_m2") or 1))
           for r in rooms if r.get("lighting_power_w") is not None and r.get("area_m2")]
    vent = [((r.get("ventilation_provided_l_s") or 0) / (r.get("area_m2") or 1))
            for r in rooms if r.get("ventilation_provided_l_s") is not None and r.get("area_m2")]
    corr = [r.get("width_m") for r in rooms
            if str(r.get("use", "")) in ("corridor", "lobby", "hall") and r.get("width_m")]
    doors = [d.get("width_m") for d in design.get("doors", []) if d.get("width_m")]

    est_kw = total_area * 0.09  # rough connected-load proxy (kW)
    panel = sysd.get("panel_kva")

    feats = {
        "total_area_m2": total_area,
        "num_storeys": float(proj.get("num_storeys", 1) or 1),
        "n_rooms": float(len(rooms)),
        "total_occupants": float(occ),
        "max_occupant_density": max(densities) if densities else 0.0,
        "mean_glazing_fraction": mean(glz) if glz else 0.0,
        "min_glazing_fraction": min(glz) if glz else 0.0,
        "mean_lighting_power_density": mean(lpd) if lpd else 0.0,
        "max_lighting_power_density": max(lpd) if lpd else 0.0,
        "mean_vent_per_m2": mean(vent) if vent else 0.0,
        "min_corridor_width_m": min(corr) if corr else 0.0,
        "max_compartment_area_m2": max(areas) if areas else 0.0,
        "sprinklered": 1.0 if sysd.get("sprinklered") else 0.0,
        "extinguisher_per_1000m2": (sysd.get("extinguisher_count", 0) / (total_area / 1000.0))
        if total_area else 0.0,
        "panel_kva_per_kw_est": (panel / est_kw) if (panel and est_kw) else 0.0,
        "wc_per_occupant": (sysd.get("wc_count", 0) / occ) if occ else 0.0,
        "accessible_wc": float(sysd.get("accessible_wc_count", 0) or 0),
        "n_ramps": float(len(sysd.get("ramps", []) or [])),
        "min_door_width_m": min(doors) if doors else 0.0,
        "typology_index": float(typology_index(proj.get("typology", ""))),
    }
    return feats


def building_to_vector(feats: dict[str, float]) -> list[float]:
    return [float(feats.get(n, 0.0)) for n in BUILDING_FEATURE_NAMES]
