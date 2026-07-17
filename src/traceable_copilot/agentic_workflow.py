"""Agentic review workflow planner for CodeTrace AI v0.7.

This does not let an LLM decide compliance. It describes a controlled multi-agent
workflow where deterministic tools produce evidence and specialist agents prepare
review packages for humans.
"""

from __future__ import annotations

from typing import Any


def _stage(stage_id: str, name: str, owner: str, status: str, inputs: list[str], outputs: list[str], gates: list[str], blockers: list[str] | None = None) -> dict[str, Any]:
    return {
        "stage_id": stage_id,
        "name": name,
        "owner_agent": owner,
        "status": status,
        "inputs": inputs,
        "outputs": outputs,
        "quality_gates": gates,
        "blockers": blockers or [],
    }


def build_agentic_review_plan(*, benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], uncertainty: dict[str, Any], release_gate: dict[str, Any]) -> dict[str, Any]:
    recall = float(benchmark.get("rule_recall", 0) or 0)
    precision = float(benchmark.get("rule_precision", 0) or 0)
    trace_raw = float(conformance.get("portfolio_traceability_score", conformance.get("traceability_score", 0)) or 0)
    trace_score = trace_raw / 100.0 if trace_raw > 1 else trace_raw
    guardrail_raw = float(guardrails.get("overall_pass_rate", guardrails.get("pass_rate", guardrails.get("release_ready_ratio", 0))) or 0)
    guardrail_score = guardrail_raw / 100.0 if guardrail_raw > 1 else guardrail_raw
    uncertain = int(uncertainty.get("borderline_finding_count", 0) or uncertainty.get("low_confidence_count", 0) or 0)
    release_status = str(release_gate.get("release_status", release_gate.get("status", "unknown")))

    blockers: list[str] = []
    if recall < 0.90:
        blockers.append("Benchmark recall below pilot threshold")
    if precision < 0.85:
        blockers.append("Benchmark precision below pilot threshold")
    if trace_score < 0.95:
        blockers.append("Traceability score needs hardening before paid pilot")
    if guardrail_score < 0.95:
        blockers.append("AI/citation guardrail coverage is incomplete")
    if uncertain > 10:
        blockers.append("Too many borderline or uncertain findings for unsupervised rollout")

    status = "pilot_ready_with_human_review" if not blockers and "green" in release_status else "controlled_pilot_only"

    stages = [
        _stage("S1", "Model intake and tenant entitlement check", "Intake Agent", "ready", ["IFC/JSON upload", "tenant policy"], ["normalized project envelope"], ["file hash captured", "rulepack entitlement verified"]),
        _stage("S2", "Ontology normalization", "BIM Semantics Agent", "ready", ["rooms", "doors", "spaces", "metadata"], ["canonical uses", "confidence tags"], ["ambiguous labels routed to reviewer"]),
        _stage("S3", "Data-quality gate", "Model QA Agent", "ready", ["normalized design"], ["missing-data findings"], ["no silent assumptions", "review limitations declared"]),
        _stage("S4", "Deterministic compliance checks", "Rules Agent", "ready", ["design envelope", "compiled rulepack"], ["raw findings"], ["LLM cannot override pass/fail", "rule ID attached"]),
        _stage("S5", "Evidence and citation grounding", "Retrieval Agent", "ready", ["raw findings", "clause bank"], ["clause-backed findings"], ["clause reference present", "source note present"]),
        _stage("S6", "Risk scoring and prioritization", "Risk Agent", "ready", ["findings"], ["P1-P4 backlog"], ["risk score reproducible", "confidence visible"]),
        _stage("S7", "Human governance and waivers", "Reviewer Workflow Agent", "human_required", ["P1/P2 findings"], ["accepted/waived/recheck states"], ["waivers never delete findings", "expiry date required"]),
        _stage("S8", "Scenario simulation and remediation", "Design Risk Twin Agent", "ready", ["baseline design", "scenario patches"], ["risk burn-down plan"], ["introduced findings tracked", "residual P1s exposed"]),
        _stage("S9", "Pilot ROI and executive reporting", "Customer Success Agent", "ready", ["risk outputs", "feedback", "time-saved assumptions"], ["dashboard", "pilot scorecard"], ["ROI assumptions explicit"]),
    ]

    return {
        "workflow_version": "agentic-review-v0.7",
        "operating_mode": status,
        "critical_blockers": blockers,
        "human_review_required_for": ["P1 findings", "missing official code source", "waivers", "ambiguous room-use mappings", "borderline measurements"],
        "autonomy_boundary": "Agents may plan, retrieve, summarize, and route work; deterministic tools decide rule outcomes; humans approve professional conclusions.",
        "stages": stages,
        "pilot_sla_targets": {
            "max_review_turnaround_minutes_for_schematic_model": 15,
            "p1_triage_same_day": True,
            "audit_manifest_generated_for_every_review": True,
            "human_reviewer_signoff_required_before_external submission": True,
        },
    }
