"""Pilot pipeline and customer expansion analytics for v0.8."""

from __future__ import annotations

from typing import Any


DEFAULT_PIPELINE = [
    {"account": "Studio Alpha", "segment": "mid_size_AE", "stage": "discovery", "projects": 2, "probability": 0.20, "potential_arr_usd": 18000},
    {"account": "Beirut Engineering Group", "segment": "engineering_consultant", "stage": "technical_pilot", "projects": 4, "probability": 0.45, "potential_arr_usd": 36000},
    {"account": "Regional Developer PMO", "segment": "owner_developer", "stage": "economic_buyer", "projects": 6, "probability": 0.30, "potential_arr_usd": 54000},
    {"account": "University Facilities Lab", "segment": "education_research", "stage": "design_partner", "projects": 1, "probability": 0.55, "potential_arr_usd": 12000},
]

STAGE_ORDER = ["lead", "discovery", "technical_pilot", "economic_buyer", "design_partner", "contracting", "won"]


def build_pilot_pipeline(pipeline: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    rows = pipeline or DEFAULT_PIPELINE
    weighted_arr = sum(float(r.get("potential_arr_usd", 0)) * float(r.get("probability", 0)) for r in rows)
    by_segment: dict[str, dict[str, Any]] = {}
    for r in rows:
        seg = str(r.get("segment", "unknown"))
        bucket = by_segment.setdefault(seg, {"account_count": 0, "weighted_arr_usd": 0.0, "projects": 0})
        bucket["account_count"] += 1
        bucket["weighted_arr_usd"] += float(r.get("potential_arr_usd", 0)) * float(r.get("probability", 0))
        bucket["projects"] += int(r.get("projects", 0) or 0)
    for bucket in by_segment.values():
        bucket["weighted_arr_usd"] = round(bucket["weighted_arr_usd"], 2)
    return {
        "model": "pilot_pipeline_v0.8",
        "account_count": len(rows),
        "weighted_pipeline_arr_usd": round(weighted_arr, 2),
        "total_potential_arr_usd": round(sum(float(r.get("potential_arr_usd", 0)) for r in rows), 2),
        "total_projects_in_pipeline": sum(int(r.get("projects", 0) or 0) for r in rows),
        "pipeline_by_segment": by_segment,
        "recommended_weekly_actions": [
            "Secure one design-partner letter from an architecture or engineering firm.",
            "Run a before/after review on a real schematic IFC or structured design case.",
            "Convert the strongest pilot into a paid advisory-only pilot with success metrics.",
        ],
        "accounts": rows,
    }
