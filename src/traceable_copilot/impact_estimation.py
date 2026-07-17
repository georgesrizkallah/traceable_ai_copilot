"""Pilot ROI and business-case model for CodeTrace AI.

The values here are configurable assumptions used to frame pilots. They are not
financial advice. The point is to help a startup team show measurable value:
time saved, avoided rework, review capacity, and payback period.
"""

from __future__ import annotations

from typing import Any

DEFAULT_ASSUMPTIONS = {
    "manual_review_hours_per_project": 12,
    "copilot_review_hours_per_project": 3,
    "average_reviewer_hourly_cost_usd": 45,
    "monthly_projects_reviewed": 8,
    "monthly_platform_price_usd": 900,
    "rework_event_cost_usd": 2500,
    "expected_rework_events_avoided_per_month": 1,
}


def build_roi_model(assumptions: dict[str, Any] | None = None) -> dict[str, Any]:
    a = {**DEFAULT_ASSUMPTIONS, **(assumptions or {})}
    manual_hours = float(a["manual_review_hours_per_project"])
    copilot_hours = float(a["copilot_review_hours_per_project"])
    hourly_cost = float(a["average_reviewer_hourly_cost_usd"])
    projects = float(a["monthly_projects_reviewed"])
    price = float(a["monthly_platform_price_usd"])
    rework_cost = float(a["rework_event_cost_usd"])
    rework_events = float(a["expected_rework_events_avoided_per_month"])

    hours_saved_project = max(0.0, manual_hours - copilot_hours)
    labor_savings = hours_saved_project * hourly_cost * projects
    rework_savings = rework_cost * rework_events
    gross_monthly_value = labor_savings + rework_savings
    net_monthly_value = gross_monthly_value - price
    roi_multiple = round(gross_monthly_value / price, 2) if price else None
    payback_days = round((price / gross_monthly_value) * 30, 1) if gross_monthly_value else None

    return {
        "assumptions": a,
        "outputs": {
            "hours_saved_per_project": round(hours_saved_project, 1),
            "monthly_hours_saved": round(hours_saved_project * projects, 1),
            "monthly_labor_savings_usd": round(labor_savings, 2),
            "monthly_rework_risk_savings_usd": round(rework_savings, 2),
            "gross_monthly_value_usd": round(gross_monthly_value, 2),
            "platform_price_usd": price,
            "net_monthly_value_usd": round(net_monthly_value, 2),
            "roi_multiple_before_intangibles": roi_multiple,
            "estimated_payback_days": payback_days,
        },
        "pilot_success_metrics": [
            "Reduce first-pass schematic review time by at least 50%.",
            "Catch at least 80% of benchmarked rule issues before manual review.",
            "Maintain zero uncited findings in exported reports.",
            "Produce at least three documented design changes from flagged issues during the pilot.",
        ],
    }
