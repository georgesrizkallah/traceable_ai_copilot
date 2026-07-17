"""Commercial segmentation and market-readiness scoring."""

from __future__ import annotations

from typing import Any

SEGMENTS = [
    {"segment": "small_architecture_firms", "pain": 4, "budget": 2, "sales_cycle": 2, "pilot_fit": 5},
    {"segment": "mid_size_architecture_engineering", "pain": 5, "budget": 4, "sales_cycle": 3, "pilot_fit": 5},
    {"segment": "large_AEC_enterprise", "pain": 5, "budget": 5, "sales_cycle": 5, "pilot_fit": 3},
    {"segment": "municipal_plan_review", "pain": 5, "budget": 3, "sales_cycle": 5, "pilot_fit": 2},
    {"segment": "BIM_consultants", "pain": 4, "budget": 3, "sales_cycle": 3, "pilot_fit": 4},
]


def build_adoption_readiness(*, roi: dict[str, Any], release_gate: dict[str, Any], pilot_feedback_workflow: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for item in SEGMENTS:
        score = item["pain"] * 0.3 + item["budget"] * 0.25 + item["pilot_fit"] * 0.3 - item["sales_cycle"] * 0.15
        rows.append({**item, "wedge_score": round(score, 2)})
    rows.sort(key=lambda r: r["wedge_score"], reverse=True)
    return {
        "market_readiness_version": "gtm-v0.6",
        "recommended_beachhead": rows[0]["segment"] if rows else None,
        "segment_scores": rows,
        "pricing_signal": {
            "roi_model": roi,
            "suggested_pilot_offer": "paid pilot or sponsored AUB incubator pilot with 2-3 design reviews and ROI report",
            "commercial_metric": "risk findings resolved per review hour saved",
        },
        "release_gate_status": release_gate.get("status") or release_gate.get("gate_status"),
        "pilot_feedback_signal": pilot_feedback_workflow.get("overall_health") or pilot_feedback_workflow.get("health"),
        "positioning_statement": "Start with mid-size AEC/BIM teams that feel code-review pain but can still adopt a focused workflow quickly.",
    }
