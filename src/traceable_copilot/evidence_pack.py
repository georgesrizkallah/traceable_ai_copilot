"""Pilot audit evidence pack for CodeTrace AI v0.9 — evidence for independent
review; not certification, and confers no professional approval."""

from __future__ import annotations

from typing import Any


def build_evidence_pack(*, benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], procurement: dict[str, Any], monitor: dict[str, Any], assurance_case: dict[str, Any]) -> dict[str, Any]:
    benchmark_recall = float(benchmark.get("rule_recall", 0) or 0)
    benchmark_precision = float(benchmark.get("rule_precision", 0) or 0)
    trace = float(conformance.get("portfolio_traceability_score", conformance.get("traceability_score", 0)) or 0)
    grounding = float(guardrails.get("average_grounding_score", guardrails.get("overall_pass_rate", 0)) or 0)
    procurement_score = float(procurement.get("overall_score", 0) or 0)
    monitor_checks = monitor.get("checks", []) if isinstance(monitor, dict) else []
    monitor_passed = sum(1 for c in monitor_checks if c.get("passed"))
    monitor_rate = round(monitor_passed / len(monitor_checks), 3) if monitor_checks else 0.0

    claims = [
        {"claim_id": "C1", "claim": "The platform can produce deterministic, traceable findings for a controlled demo rulepack.", "evidence": ["benchmark_evaluation.json", "traceability_conformance.json", "grounded_ai_guardrail_audit.json"], "status": "supported" if benchmark_recall >= 0.9 and trace >= 95 else "needs_work"},
        {"claim_id": "C2", "claim": "The platform is appropriate for advisory pilot use, not official certification.", "evidence": ["pilot_assurance_case.json", "rulepack_lifecycle_plan.json", "deployment_constraints.json"], "status": "supported"},
        {"claim_id": "C3", "claim": "The platform has a path toward enterprise procurement readiness.", "evidence": ["deployment_constraints.json", "enterprise_api_contract_v09.json", "continuous_assurance_monitor.json"], "status": "supported" if procurement_score >= 75 else "needs_work"},
        {"claim_id": "C4", "claim": "The platform can be audited over time through repeatable monitors and append-only event records.", "evidence": ["continuous_assurance_monitor.json", "system_of_record_event_ledger.json", "pilot_certification_evidence_pack_v09.json"], "status": "supported" if monitor_rate >= 0.75 else "needs_work"},
    ]
    return {
        "pack_version": "pilot-certification-evidence-pack-v0.9",
        "intended_use": "Controlled advisory pilot for early-stage design-risk review; not official code approval or legal certification.",
        "summary_metrics": {
            "benchmark_recall": benchmark_recall,
            "benchmark_precision": benchmark_precision,
            "traceability_score_percent": trace,
            "grounding_score_percent": grounding,
            "deployment_constraints_score": procurement_score,
            "monitor_pass_rate": monitor_rate,
        },
        "claims": claims,
        "open_controls": [
            "Replace demo clauses with one authorized/professionally reviewed rulepack subset.",
            "Run third-party professional review on false positives and false negatives.",
            "Add persistent tenant audit store before external paid deployment.",
        ],
        "decision": "ready_for_controlled_design_partner_pilot" if all(c["status"] == "supported" for c in claims) else "pilot_after_controls",
        "assurance_case_linkage": assurance_case.get("case_version") or assurance_case.get("assurance_case_version") or "pilot_assurance_case.json",
    }
