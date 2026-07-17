"""Optional IFC extraction helpers.

This module is intentionally conservative. IFC authoring tools vary a lot in how
spaces, quantities, and door relationships are stored. For the MVP, this extracts
basic IfcSpace and IfcDoor metadata when IfcOpenShell is installed, and returns a
JSON structure compatible with the rule engine.
"""

from __future__ import annotations

from typing import Any


def _get_attr(obj: Any, name: str, default: Any = None) -> Any:
    try:
        return getattr(obj, name, default)
    except Exception:
        return default


def extract_design_from_ifc(ifc_path: str) -> dict[str, Any]:
    try:
        import ifcopenshell  # type: ignore
        import ifcopenshell.util.element  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "IfcOpenShell is not installed. Install it with `pip install ifcopenshell` "
            "or use JSON input for the MVP."
        ) from exc

    model = ifcopenshell.open(ifc_path)

    # Length-unit scale (model units -> metres), so dimensions normalise correctly.
    try:
        import ifcopenshell.util.unit  # type: ignore
        scale = ifcopenshell.util.unit.calculate_unit_scale(model)
    except Exception:
        scale = 1.0

    rooms: list[dict[str, Any]] = []
    for space in model.by_type("IfcSpace"):
        psets = ifcopenshell.util.element.get_psets(space)
        qto = {}
        for _, values in psets.items():
            if isinstance(values, dict):
                qto.update(values)
        area = (
            qto.get("NetFloorArea")
            or qto.get("GrossFloorArea")
            or qto.get("Area")
            or qto.get("Qto_SpaceBaseQuantities.NetFloorArea")
        )
        rooms.append(
            {
                "id": _get_attr(space, "GlobalId", None) or _get_attr(space, "Name", "unknown"),
                "name": _get_attr(space, "LongName", None) or _get_attr(space, "Name", "Unnamed space"),
                "use": str(_get_attr(space, "ObjectType", "habitable") or "habitable").lower(),
                "area_m2": area,
                "width_m": None,
                "length_m": None,
                "doors": [],
                "source_ifc_type": "IfcSpace",
            }
        )

    doors: list[dict[str, Any]] = []
    for door in model.by_type("IfcDoor"):
        psets = ifcopenshell.util.element.get_psets(door)
        clear_width = None
        for _, values in psets.items():
            if not isinstance(values, dict):
                continue
            clear_width = clear_width or values.get("ClearWidth") or values.get("Width")
        doors.append(
            {
                "id": _get_attr(door, "GlobalId", None) or _get_attr(door, "Name", "unknown"),
                "name": _get_attr(door, "Name", "Unnamed door"),
                "width_m": clear_width,
                "connects": [],
                "is_egress": False,
                "source_ifc_type": "IfcDoor",
            }
        )

    # Structural members + reinforcement (BIM auto-ingestion for the engineering engine).
    members: list[dict[str, Any]] = []
    struct_project: dict[str, Any] = {}
    struct_warnings: list[str] = []
    try:
        from .ifc_structural import extract_structural_members
        members, struct_project, struct_warnings = extract_structural_members(
            model, ifcopenshell.util.element, scale)
    except Exception as exc:  # pragma: no cover - defensive
        struct_warnings = [f"Structural IFC extraction skipped: {exc}"]

    project: dict[str, Any] = {
        "name": ifc_path,
        "building_type": "unknown",
        "code_profile": "MVP_DEMO_CODE_V1",
        "source": "IFC extraction MVP",
    }
    project.update(struct_project)

    warnings = [
        "IFC extraction is partial. Width, adjacency, egress paths, exits, and setbacks may need manual enrichment."
    ] + struct_warnings

    return {
        "project": project,
        "rooms": rooms,
        "doors": doors,
        "members": members,
        "corridors": [],
        "egress_paths": [],
        "exits": [],
        "occupant_load": 0,
        "setbacks": {},
        "warnings": warnings,
    }
