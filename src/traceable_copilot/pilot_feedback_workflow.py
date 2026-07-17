"""Customer-success and expansion analytics for a pilot SaaS motion."""

from __future__ import annotations

from typing import Any


def build_pilot_feedback_dashboard(*, roi: dict[str, Any], feedback: dict[str, Any], portfolio: dict[str, Any], release_gate: dict[str, Any]) -> dict[str, Any]:
    outputs = roi.get("outputs", {})
    # Support both current feedback schema and future nested quality_signals schema.
    decision_counts = feedback.get("decision_counts", {})
    event_count = float(feedback.get("feedback_event_count", 0) or 0)
    confirmation_rate = float(
        feedback.get("quality_signals", {}).get("confirmation_rate", 0)
        or ((decision_counts.get("confirmed", 0) + decision_counts.get("resolved", 0)) / event_count if event_count else 0)
    )
    false_positive_rate = float(
        feedback.get("quality_signals", {}).get("false_positive_rate", 0)
        or feedback.get("false_positive_rate", 0)
        or 0
    )
    total_cases = int(portfolio.get("case_count", 0) or 0)
    monthly_value = float(outputs.get("gross_monthly_value_usd", 0) or 0)
    platform_price = float(roi.get("inputs", {}).get("monthly_platform_price_usd", 1) or 1)
    roi_multiple = float(outputs.get("roi_multiple", outputs.get("roi_multiple_before_intangibles", 0)) or 0)

    expansion_score = 0
    reasons = []
    if roi_multiple >= 3:
        expansion_score += 30
        reasons.append("ROI multiple is above pilot expansion threshold.")
    if confirmation_rate >= 0.65:
        expansion_score += 25
        reasons.append("Reviewer confirmation rate suggests useful findings.")
    if false_positive_rate <= 0.2:
        expansion_score += 20
        reasons.append("False-positive rate is within early pilot tolerance.")
    if total_cases >= 10:
        expansion_score += 15
        reasons.append("Benchmark portfolio contains enough variation for a credible demo.")
    if release_gate.get("overall_status") in {"green", "amber"}:
        expansion_score += 10
        reasons.append("Release gates do not block a controlled pilot.")

    return {
        "dashboard_type": "pilot_customer_success_and_expansion",
        "health_score": min(expansion_score, 100),
        "health_band": "expand" if expansion_score >= 75 else ("nurture" if expansion_score >= 50 else "risk"),
        "monthly_value_usd": monthly_value,
        "platform_price_usd": platform_price,
        "roi_multiple": roi_multiple,
        "confirmation_rate": confirmation_rate,
        "false_positive_rate": false_positive_rate,
        "portfolio_case_count": total_cases,
        "release_gate_status": release_gate.get("overall_status"),
        "expansion_reasons": reasons,
        "next_customer_success_actions": [
            "Run a two-week supervised pilot on one live schematic project.",
            "Collect reviewer decisions on every P1/P2 finding.",
            "Turn confirmed findings into a case study with before/after risk burn-down.",
            "Identify the next rulepack requested by the pilot office.",
        ],
    }
