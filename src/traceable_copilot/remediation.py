"""Actionable remediation layer.

The compliance engine identifies risk; this module converts findings into a
prioritized design backlog with practical owner/effort tags. It deliberately uses
transparent templates instead of pretending to generate certified legal advice.
"""

from __future__ import annotations

from typing import Any

DISCIPLINE_BY_TYPE = {
    "min_room_area": "Architecture / Planning",
    "min_room_width": "Architecture / Planning",
    "min_door_width": "Architecture / Life Safety",
    "accessible_door_width": "Architecture / Accessibility",
    "max_travel_distance": "Life Safety / Code",
    "max_computed_travel_distance": "Life Safety / Code",
    "min_exit_count_by_occupancy": "Life Safety / Code",
    "min_egress_capacity": "Life Safety / Code",
    "min_corridor_width": "Architecture / Life Safety",
    "max_dead_end_corridor": "Life Safety / Code",
    "exit_separation_ratio": "Life Safety / Code",
    "room_has_door": "Architecture / BIM QA",
    "door_connectivity": "BIM QA",
    "min_setback": "Zoning / Site Planning",
    "required_project_fields": "BIM QA / Project Controls",
    "required_room_fields": "BIM QA",
    "unknown_room_use": "BIM QA / Code",
    "fire_rating_presence": "Fire / Life Safety",
}


def _effort(priority: str, status: str, check_type: str) -> str:
    if priority == "P1" or status == "fail":
        if check_type in {"min_exit_count_by_occupancy", "exit_separation_ratio", "max_computed_travel_distance"}:
            return "Medium–High: may require layout or exit-strategy revision"
        return "Medium: likely requires drawing/model revision"
    if priority == "P2":
        return "Low–Medium: usually resolvable by model correction or local layout adjustment"
    return "Low: verify metadata or document an assumption"


def _commercial_label(finding: dict[str, Any]) -> str:
    status = str(finding.get("status", "info")).lower()
    priority = str(finding.get("priority", "P4"))
    if priority == "P1" or status == "fail":
        return "Blocker candidate before permit coordination"
    if priority == "P2":
        return "Design coordination risk"
    return "Data-quality / review note"


def enrich_with_remediation(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for f in findings:
        item = dict(f)
        ct = str(item.get("check_type", ""))
        actions = list(item.get("suggested_actions") or [])
        item["remediation"] = {
            "owner_discipline": DISCIPLINE_BY_TYPE.get(ct, "Architecture / Code Review"),
            "estimated_effort": _effort(str(item.get("priority", "P4")), str(item.get("status", "info")), ct),
            "business_impact": _commercial_label(item),
            "recommended_next_step": actions[0] if actions else "Review the finding with the responsible designer and document the decision.",
            "decision_options": [
                {"option": "Revise design", "when_to_use": "The measured condition is clearly below the configured threshold."},
                {"option": "Correct model data", "when_to_use": "The issue appears to come from missing/incorrect BIM metadata."},
                {"option": "Escalate to code expert", "when_to_use": "The condition may rely on exceptions, local amendments, or professional judgment."},
            ],
        }
        enriched.append(item)
    return enriched
