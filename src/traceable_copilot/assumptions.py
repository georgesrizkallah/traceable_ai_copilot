"""Assumption and data-gap generation.

Incubator positioning: the tool should not pretend a model is complete. It should
surface what it had to assume so architects can improve the model or overrule it.
"""

from __future__ import annotations

from typing import Any


def infer_assumptions(design: dict[str, Any]) -> list[dict[str, Any]]:
    assumptions: list[dict[str, Any]] = []
    project = design.get("project", {})
    if not project.get("jurisdiction"):
        assumptions.append({
            "assumption_id": "A-001",
            "level": "project",
            "message": "No jurisdiction was provided; the demo rule profile is being used.",
            "impact": "Clause references and thresholds are not legal determinations.",
        })
    if design.get("occupant_load") in (None, ""):
        assumptions.append({
            "assumption_id": "A-002",
            "level": "calculation",
            "message": "Occupant load was not explicitly provided and may be estimated from room areas.",
            "impact": "Exit-count and egress-capacity findings may change after official occupant-load calculation.",
        })
    if not design.get("adjacency") and not design.get("egress_paths"):
        assumptions.append({
            "assumption_id": "A-003",
            "level": "model_graph",
            "message": "No adjacency or explicit egress path data was provided.",
            "impact": "Travel-distance checks may be limited to door connectivity or marked as unverifiable.",
        })
    for room in design.get("rooms", []):
        if room.get("area_m2") is None:
            assumptions.append({
                "assumption_id": f"A-ROOM-{room.get('id', 'UNKNOWN')}-AREA",
                "level": "room",
                "element_id": room.get("id"),
                "message": "Room area is missing.",
                "impact": "Area, occupancy, and some egress calculations may be unavailable.",
            })
        if not room.get("use"):
            assumptions.append({
                "assumption_id": f"A-ROOM-{room.get('id', 'UNKNOWN')}-USE",
                "level": "room",
                "element_id": room.get("id"),
                "message": "Room use/classification is missing.",
                "impact": "Applicability of use-specific code rules may be uncertain.",
            })
    return assumptions
