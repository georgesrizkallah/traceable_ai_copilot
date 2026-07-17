"""Capital allocation and milestone roadmap for v0.9 startup planning."""

from __future__ import annotations

from typing import Any


def build_research_resource_plan(*, research_cost_model: dict[str, Any], pilot_pipeline: dict[str, Any]) -> dict[str, Any]:
    month36_arr = float(research_cost_model.get("summary", {}).get("month_36_arr_run_rate_usd", 0) or 0)
    weighted_pipeline = float(pilot_pipeline.get("weighted_pipeline_arr_usd", 0) or 0)
    budget = 150_000
    allocations = [
        {"category": "rulepack professional validation", "amount_usd": 30000, "why": "Turn demo rules into one defensible commercial pilot pack."},
        {"category": "BIM/Revit/IFC connector hardening", "amount_usd": 35000, "why": "Reduce adoption friction for architecture and engineering teams."},
        {"category": "security, tenant storage, audit infrastructure", "amount_usd": 25000, "why": "Satisfy procurement and pilot data-protection requirements."},
        {"category": "pilot delivery and customer success", "amount_usd": 25000, "why": "Convert design partners into paid references."},
        {"category": "founder runway and demo-day operations", "amount_usd": 25000, "why": "Keep execution focused through the first validated pilots."},
        {"category": "contingency", "amount_usd": 10000, "why": "Absorb integration, legal, and technical uncertainty."},
    ]
    milestones = [
        {"month": 1, "milestone": "Secure two design-partner LOIs and choose one official/authorized rulepack subset.", "investor_signal": "market pull validated"},
        {"month": 2, "milestone": "Run first real IFC/JSON pilot review with human reviewer feedback.", "investor_signal": "product workflow validated"},
        {"month": 3, "milestone": "Ship connector MVP and signed rulepack release workflow.", "investor_signal": "integration moat emerging"},
        {"month": 4, "milestone": "Convert one design partner into paid pilot or annualized subscription.", "investor_signal": "commercial willingness to pay"},
        {"month": 6, "milestone": "Publish pilot case study with hours saved, false-positive rate, and review-cycle reduction.", "investor_signal": "seed narrative ready"},
    ]
    return {
        "plan_version": "capital-and-milestones-v0.9",
        "recommended_preseed_or_grant_target_usd": budget,
        "allocation_total_usd": sum(a["amount_usd"] for a in allocations),
        "allocations": allocations,
        "milestones": milestones,
        "current_model_signals": {
            "month_36_arr_run_rate_usd_from_model": month36_arr,
            "weighted_pipeline_arr_usd_from_model": weighted_pipeline,
            "interpretation": "The current model is directional; incubator submission should focus on validated pilots, not speculative ARR promises.",
        },
        "non_dilutive_funding_angle": "University incubator support should be used to validate rulepack rights, professional review, and early pilots before venture financing.",
    }
