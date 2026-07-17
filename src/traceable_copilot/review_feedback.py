"""Human-in-the-loop reviewer feedback analytics."""

from __future__ import annotations

from collections import Counter
from typing import Any

VALID_DECISIONS = {"confirmed", "false_positive", "needs_more_information", "waived", "resolved"}


def summarize_feedback(feedback_events: list[dict[str, Any]]) -> dict[str, Any]:
    decisions = Counter()
    by_rule = Counter()
    by_owner = Counter()
    invalid = []
    for event in feedback_events:
        decision = str(event.get("decision", "")).lower()
        if decision not in VALID_DECISIONS:
            invalid.append(event)
            decision = "invalid"
        decisions[decision] += 1
        by_rule[str(event.get("rule_id", "unknown"))] += 1
        by_owner[str(event.get("reviewer_role", "unknown"))] += 1
    total = len(feedback_events)
    confirmed = decisions.get("confirmed", 0) + decisions.get("resolved", 0)
    false_positive_rate = round(decisions.get("false_positive", 0) / total, 3) if total else 0.0
    actionability_rate = round(confirmed / total, 3) if total else 0.0
    return {
        "feedback_event_count": total,
        "decision_counts": dict(decisions),
        "false_positive_rate": false_positive_rate,
        "actionability_rate": actionability_rate,
        "most_reviewed_rules": by_rule.most_common(10),
        "reviewer_roles": dict(by_owner),
        "invalid_events": invalid,
        "learning_loop_recommendations": [
            "Use confirmed findings to tune rule priority and remediation templates.",
            "Use false positives to refine applicability conditions, not to let the LLM override deterministic checks.",
            "Use needs-more-information events to improve BIM export requirements and onboarding checklists.",
        ],
    }
