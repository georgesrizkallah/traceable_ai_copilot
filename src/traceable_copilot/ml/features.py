"""Feature extraction for the learned models.

Turns a structural member + project context into a fixed numeric feature vector.
The same extractor is used for training (on engine-labelled synthetic designs)
and at inference time, so there is no train/serve skew.
"""

from __future__ import annotations

import math
from typing import Any

# Stable, ordered feature names (the column contract for every model).
FEATURE_NAMES: list[str] = [
    "thickness_mm",
    "width_mm",
    "span_mm",
    "cover_mm",
    "link_dia_mm",
    "main_bar_dia_mm",
    "layers",
    "bars_per_layer",
    "bar_spacing_mm",
    "fck_mpa",
    "fyk_mpa",
    "aggregate_max_mm",
    "exposure_severity",      # ordinal 0..7 from X0..XS3
    "is_water_retaining",     # 0/1
    "is_wall",                # member-type one-hots
    "is_slab",
    "is_beam",
    "is_base_slab",
    "has_base_joint",         # 0/1
    "waterstop_present",      # 0/1
    "waterstop_height_mm",
    "as_provided_mm2",        # derived
    "available_depth_mm",     # derived: thickness - 2*cover - 2*link
    "span_depth_ratio",       # derived
    "clear_bar_spacing_mm",   # derived
]

_EXPOSURE_ORDINAL = {
    "X0": 0, "XC1": 1, "XC2": 2, "XC3": 3, "XC4": 4,
    "XD1": 5, "XS1": 5, "XD2": 6, "XS2": 6, "XD3": 7, "XS3": 7,
}

_WR_TYPES = {"water_tank", "watertank", "manhole", "reservoir", "tank", "wet_well", "sump"}


def _area_mm2(dia: float) -> float:
    return math.pi / 4.0 * dia * dia


def member_to_features(member: dict[str, Any], project: dict[str, Any] | None = None) -> dict[str, float]:
    project = project or {}
    rein = member.get("reinforcement", {}) or {}
    mtype = str(member.get("type", "")).lower()

    thickness = float(member.get("thickness_mm", 0) or 0)
    width = float(member.get("width_mm", 1000) or 1000)
    span = float(member.get("span_mm", 0) or 0)
    cover = float(member.get("cover_mm", 0) or 0)
    link = float(member.get("link_dia_mm", 0) or 0)
    dia = float(rein.get("main_bar_dia_mm", 0) or 0)
    layers = float(rein.get("layers", 0) or 0)
    per = float(rein.get("bars_per_layer", 0) or 0)
    spacing = float(rein.get("bar_spacing_mm", 0) or 0)

    concrete = project.get("concrete", {}) or {}
    steel = project.get("steel", {}) or {}
    fck = float(concrete.get("fck_mpa", 30) or 30)
    fyk = float(steel.get("fyk_mpa", 500) or 500)
    agg = float(member.get("aggregate_max_mm", project.get("aggregate_max_mm", 20)) or 20)

    exposure = member.get("exposure_class") or project.get("exposure_class") or "XC1"
    exposure_sev = float(_EXPOSURE_ORDINAL.get(exposure, 1))

    wr = member.get("water_retaining")
    if wr is None:
        wr = str(project.get("structure_type", "")).lower() in _WR_TYPES
    wr = 1.0 if wr else 0.0

    base_joint = 0.0
    waterstop = 0.0
    ws_height = 0.0
    for j in member.get("joints", []) or []:
        loc = str(j.get("location", "")).lower()
        if loc in ("wall_base", "base", "wall_to_base", "wall-base", "kicker"):
            base_joint = 1.0
            if j.get("waterstop"):
                waterstop = 1.0
            ws_height = float(j.get("waterstop_height_above_base_mm",
                                    j.get("kicker_height_mm", 0)) or 0)

    as_provided = float(rein.get("as_provided_mm2", 0) or 0)
    if not as_provided and dia and layers and per:
        as_provided = layers * per * _area_mm2(dia)

    avail_depth = max(0.0, thickness - 2 * cover - 2 * link)
    d_eff = thickness - cover - link - dia / 2.0 if thickness else 0.0
    span_depth = span / d_eff if (span and d_eff > 0) else 0.0
    clear_spacing = (spacing - dia) if spacing else (
        ((width - 2 * cover - 2 * link - per * dia) / (per - 1)) if per > 1 else 0.0)

    feats = {
        "thickness_mm": thickness, "width_mm": width, "span_mm": span, "cover_mm": cover,
        "link_dia_mm": link, "main_bar_dia_mm": dia, "layers": layers, "bars_per_layer": per,
        "bar_spacing_mm": spacing, "fck_mpa": fck, "fyk_mpa": fyk, "aggregate_max_mm": agg,
        "exposure_severity": exposure_sev, "is_water_retaining": wr,
        "is_wall": 1.0 if mtype == "wall" else 0.0,
        "is_slab": 1.0 if mtype == "slab" else 0.0,
        "is_beam": 1.0 if mtype == "beam" else 0.0,
        "is_base_slab": 1.0 if mtype == "base_slab" else 0.0,
        "has_base_joint": base_joint, "waterstop_present": waterstop,
        "waterstop_height_mm": ws_height, "as_provided_mm2": as_provided,
        "available_depth_mm": avail_depth, "span_depth_ratio": span_depth,
        "clear_bar_spacing_mm": max(0.0, clear_spacing),
    }
    return feats


def features_to_vector(feats: dict[str, float]) -> list[float]:
    return [float(feats.get(name, 0.0)) for name in FEATURE_NAMES]
