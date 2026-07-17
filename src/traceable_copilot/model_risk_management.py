"""Model risk management register for AI-assisted compliance workflows."""

from __future__ import annotations

from typing import Any


def build_model_risk_management(*, guardrails: dict[str, Any], uncertainty: dict[str, Any], adversarial: dict[str, Any]) -> dict[str, Any]:
    guard_score = float(guardrails.get("average_grounding_score", guardrails.get("overall_pass_rate", 0)) or 0)
    borderline = int(uncertainty.get("borderline_finding_count", 0) or uncertainty.get("low_confidence_count", 0) or 0)
    adversarial_cases = adversarial.get("scenario_count", len(adversarial.get("scenarios", []))) if isinstance(adversarial, dict) else 0
    risks = [
        {"risk_id": "MR-001", "risk": "AI explanation overstates legal certainty.", "control": "Advisory-only language, clause grounding audit, human signoff for P1/P2.", "residual_level": "medium"},
        {"risk_id": "MR-002", "risk": "BIM metadata is incomplete or mislabeled.", "control": "Ontology confidence, missing-data findings, assumptions ledger.", "residual_level": "medium" if borderline else "low"},
        {"risk_id": "MR-003", "risk": "Rulepack thresholds are wrong or not authorized.", "control": "Rulepack lifecycle, professional validation, signed releases, no silent updates.", "residual_level": "high_until_official_pack"},
        {"risk_id": "MR-004", "risk": "Users treat prototype outputs as official approval.", "control": "UI disclaimers, pilot MOU, report footer, reviewer approval workflow.", "residual_level": "medium"},
        {"risk_id": "MR-005", "risk": "Regression after a new release.", "control": "Benchmark suite, adversarial tests, continuous assurance monitor, CI gates.", "residual_level": "low" if adversarial_cases >= 4 else "medium"},
    ]
    readiness = round(min(100, 0.45 * guard_score + 10 * min(adversarial_cases, 5) + (20 if borderline <= 5 else 10)), 1)
    return {
        "framework_version": "model-risk-management-v0.9",
        "readiness_score": readiness,
        "risk_count": len(risks),
        "high_residual_risks": [r for r in risks if str(r["residual_level"]).startswith("high")],
        "risks": risks,
        "review_cadence": {
            "every_release": ["benchmark regression", "guardrail audit", "evidence-pack refresh"],
            "every_rulepack_update": ["professional review", "clause source check", "tenant notification"],
            "every_pilot": ["false-positive review", "human decision analytics", "ROI validation"],
        },
    }
