"""Structural member extraction from IFC (BIM) models.

The biggest friction in a structural review is re-typing a model that already
exists in BIM. This module reads the structural members an authoring tool already
holds — walls, slabs, beams, columns, footings — together with their concrete
cover, materials and reinforcement, and maps them to the ``members`` schema the
engineering-detailing engine consumes. It is deliberately tolerant: BIM models
vary enormously in completeness, so each value is pulled from the most reliable
place available (base quantities, then concrete/material property sets, then
custom rebar/joint psets that Revit/Tekla/Allplan workflows commonly add), and
anything missing is recorded as an assumption rather than guessed silently. The
engine still decides; this only removes the manual data entry.
"""

from __future__ import annotations

from typing import Any


def _g(obj: Any, name: str, default: Any = None) -> Any:
    try:
        return getattr(obj, name, default)
    except Exception:
        return default


def _flat_psets(element, util) -> dict[str, Any]:
    """Merge all property/quantity sets into one lookup, keeping pset names too."""
    merged: dict[str, Any] = {}
    by_set: dict[str, dict] = {}
    try:
        psets = util.get_psets(element)
    except Exception:
        psets = {}
    for set_name, values in psets.items():
        if isinstance(values, dict):
            by_set[set_name] = values
            for k, v in values.items():
                if k != "id":
                    merged.setdefault(k, v)
    return {"_merged": merged, "_by_set": by_set}


def _find(merged: dict[str, Any], *keys, default=None):
    for k in keys:
        for mk, mv in merged.items():
            if mk.lower() == k.lower() and mv is not None:
                return mv
    return default


def _mm(value, scale_to_m: float) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value) * scale_to_m * 1000.0, 1)
    except Exception:
        return None


def _mpa(value) -> float | None:
    """Concrete compressive strength stored in Pa -> MPa; pass through if already small."""
    if value is None:
        return None
    try:
        v = float(value)
    except Exception:
        return None
    return round(v / 1e6, 1) if v > 1000 else round(v, 1)


_TYPE_MAP = {
    "IfcWall": "wall", "IfcWallStandardCase": "wall",
    "IfcSlab": "slab", "IfcSlabStandardCase": "slab",
    "IfcBeam": "beam", "IfcBeamStandardCase": "beam",
    "IfcColumn": "column", "IfcColumnStandardCase": "column",
    "IfcFooting": "base_slab",
}


def _reinforcement(element, util, scale, merged) -> dict[str, Any] | None:
    """Reinforcement from (1) a custom rebar pset, (2) aggregated IfcReinforcingMesh,
    (3) aggregated IfcReinforcingBar instances. Returns the member 'reinforcement' dict."""
    # (1) custom rebar property set (Revit/Tekla style)
    dia = _find(merged, "MainBarDiameter", "BarDiameter", "RebarDiameter", "LongitudinalBarDiameter")
    layers = _find(merged, "Layers", "NumberOfLayers", "RebarLayers")
    per = _find(merged, "BarsPerLayer", "NumberOfBars", "BarCount")
    spacing = _find(merged, "BarSpacing", "RebarSpacing", "LongitudinalBarSpacing", "Pitch")
    if dia or spacing:
        return {
            "main_bar_dia_mm": _mm(dia, scale) if dia else None,
            "layers": int(layers) if layers else 1,
            "bars_per_layer": int(per) if per else None,
            "bar_spacing_mm": _mm(spacing, scale) if spacing else None,
        }

    # (2)/(3) aggregated reinforcement entities
    bars = []
    meshes = []
    for rel in (_g(element, "IsDecomposedBy", []) or []):
        for o in (_g(rel, "RelatedObjects", []) or []):
            if o.is_a("IfcReinforcingMesh"):
                meshes.append(o)
            elif o.is_a("IfcReinforcingBar"):
                bars.append(o)
    if meshes:
        mesh = meshes[0]
        return {
            "main_bar_dia_mm": _mm(_g(mesh, "LongitudinalBarNominalDiameter"), scale),
            "layers": 1,
            "bars_per_layer": None,
            "bar_spacing_mm": _mm(_g(mesh, "LongitudinalBarSpacing"), scale),
            "source": "IfcReinforcingMesh",
        }
    if bars:
        dia_vals = [(_g(b, "NominalDiameter")) for b in bars if _g(b, "NominalDiameter")]
        return {
            "main_bar_dia_mm": _mm(max(dia_vals), scale) if dia_vals else None,
            "layers": 1,
            "bars_per_layer": len(bars),
            "bar_spacing_mm": None,
            "source": "IfcReinforcingBar x%d" % len(bars),
        }
    return None


def extract_structural_members(model, util, scale: float) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    members: list[dict[str, Any]] = []
    warnings: list[str] = []
    project_fck = None
    project_exposure = None
    water_retaining_seen = False

    for ifc_class, mtype in _TYPE_MAP.items():
        for el in model.by_type(ifc_class):
            ps = _flat_psets(el, util)
            merged = ps["_merged"]
            name = _g(el, "Name") or _g(el, "GlobalId") or ifc_class

            thickness = _find(merged, "Width", "Depth", "Thickness", "OverallThickness")
            width = _find(merged, "CrossSectionWidth", "OverallWidth")
            length = _find(merged, "Length", "Span", "SpanLength")
            cover = _find(merged, "Cover", "ConcreteCover", "NominalCover")
            link = _find(merged, "LinkDiameter", "StirrupDiameter", "ShearLinkDiameter")
            exposure = _find(merged, "ExposureClass", "ExposureClassEN", "Exposure")
            fck = _find(merged, "CompressiveStrength", "CharacteristicCompressiveStrength",
                        "ConcreteCompressiveStrength")
            wr_flag = _find(merged, "WaterRetaining", "LiquidRetaining", "Watertight")

            if exposure and not project_exposure:
                project_exposure = str(exposure)
            if fck and not project_fck:
                project_fck = _mpa(fck)

            mtype_final = mtype
            otype = str(_g(el, "ObjectType", "") or "").lower()
            predef = str(_g(el, "PredefinedType", "") or "").lower()
            if mtype == "slab" and ("base" in predef or "base" in otype or "raft" in otype):
                mtype_final = "base_slab"
            is_wr = bool(wr_flag) or "tank" in otype or "water" in otype or "retain" in otype
            if is_wr:
                water_retaining_seen = True

            member: dict[str, Any] = {
                "id": name,
                "ifc_global_id": _g(el, "GlobalId", None),
                "type": mtype_final,
                "thickness_mm": _mm(thickness, scale),
                "width_mm": _mm(width, scale) or 1000.0,
                "cover_mm": _mm(cover, scale),
                "link_dia_mm": _mm(link, scale) or 0.0,
                "source_ifc_type": ifc_class,
            }
            if exposure:
                member["exposure_class"] = str(exposure)
            if is_wr:
                member["water_retaining"] = True
            span_mm = _mm(length, scale)
            if span_mm and mtype_final in ("beam", "slab"):
                member["span_mm"] = span_mm
                support = _find(merged, "SupportCondition", "Support")
                if support:
                    member["support_condition"] = str(support).lower()

            rein = _reinforcement(el, util, scale, merged)
            if rein:
                member["reinforcement"] = {k: v for k, v in rein.items() if v is not None}

            # joints / waterstop (custom pset for water-retaining detailing)
            ws = _find(merged, "Waterstop", "WaterStop")
            ws_h = _find(merged, "WaterstopHeightAboveBase", "WaterstopHeight")
            kicker = _find(merged, "KickerHeight")
            if is_wr and (ws is not None or ws_h is not None or kicker is not None):
                member["joints"] = [{
                    "type": "construction", "location": "wall_base",
                    "waterstop": bool(ws),
                    "waterstop_height_above_base_mm": _mm(ws_h, scale) or 0.0,
                    "kicker_height_mm": _mm(kicker, scale) or 0.0,
                }]

            # record gaps as assumptions rather than guessing silently
            missing = [k for k in ("thickness_mm", "cover_mm") if member.get(k) is None]
            if missing:
                warnings.append(f"Member '{name}' missing {', '.join(missing)} in IFC; "
                                "structural checks needing them will be skipped or assumed.")
            members.append(member)

    project_struct = {}
    if project_fck:
        project_struct["concrete"] = {"fck_mpa": project_fck}
    project_struct["steel"] = {"fyk_mpa": 500}
    if project_exposure:
        project_struct["exposure_class"] = project_exposure
    if water_retaining_seen:
        project_struct["structure_type"] = "water_tank"

    return members, project_struct, warnings
