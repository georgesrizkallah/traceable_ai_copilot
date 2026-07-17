"""v0.8 next-level platform output generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .assurance_monitor import build_continuous_assurance_monitor
from .bcf_exporter import findings_to_bcf_like
from .research_cost_model import build_research_cost_model
from .loader import load_json, save_json
from .pilot_analytics import build_pilot_pipeline
from .deployment_constraints import build_deployment_constraints
from .semantic_diff import compare_design_semantics
from .system_of_record import build_event_ledger


def write_v08_outputs(*, root: Path, results: dict[str, Any], benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], uncertainty: dict[str, Any], release_gate: dict[str, Any], roi: dict[str, Any], integration_manifest: dict[str, Any], out: Path) -> dict[str, Any]:
    procurement = build_deployment_constraints(conformance=conformance, guardrails=guardrails, release_gate=release_gate, integration_manifest=integration_manifest, roi=roi)
    save_json(procurement, out / "deployment_constraints.json")

    financial = build_research_cost_model()
    save_json(financial, out / "research_cost_model_report_v08.json")

    pipeline = build_pilot_pipeline()
    save_json(pipeline, out / "pilot_pipeline_v08.json")

    monitor = build_continuous_assurance_monitor(benchmark=benchmark, conformance=conformance, guardrails=guardrails, uncertainty=uncertainty, procurement=procurement)
    save_json(monitor, out / "continuous_assurance_monitor.json")

    ledger = build_event_ledger(results)
    save_json(ledger, out / "system_of_record_event_ledger.json")

    case10_name = "case_10_mixed_use_high_risk.json"
    revised_name = "case_10_mixed_use_high_risk_revision_a.json"
    baseline_design_path = root / "data" / "cases" / case10_name
    revised_design_path = root / "data" / "cases_revised" / revised_name
    semantic_diff = {}
    if baseline_design_path.exists() and revised_design_path.exists() and case10_name in results:
        revised_report_path = out / "case_10_mixed_use_high_risk_revision_a_report.json"
        if revised_report_path.exists():
            semantic_diff = compare_design_semantics(
                load_json(baseline_design_path),
                load_json(revised_design_path),
                results[case10_name],
                load_json(revised_report_path),
            )
            save_json(semantic_diff, out / "semantic_design_risk_diff_v08.json")

    case10_result = results.get(case10_name, {})
    bcf_like = findings_to_bcf_like(case10_result.get("findings", []), case10_result.get("project", {}))
    save_json(bcf_like, out / "case_10_bcf_like_coordination_package.json")

    next_level_score = round(
        procurement.get("overall_score", 0) * 0.20
        + monitor_score(monitor) * 0.15
        + min(100, financial["summary"]["month_36_arr_run_rate_usd"] / 5000) * 0.15
        + min(100, pipeline["weighted_pipeline_arr_usd"] / 800) * 0.10
        + min(100, ledger["high_value_event_count"] * 4) * 0.10
        + (100 if semantic_diff.get("risk_reduction", 0) > 0 else 65) * 0.10
        + float(conformance.get("portfolio_traceability_score", 0) or 0) * 0.10
        + float(guardrails.get("average_grounding_score", 0) or 0) * 0.10,
        1,
    )
    scorecard = {
        "scorecard": "next_level_platform_scorecard_v0.8",
        "overall_score": next_level_score,
        "overall_status": "incubator_demo_day_ready" if next_level_score >= 88 else "strong_controlled_pilot_candidate",
        "why_it_is_next_level": [
            "Connects compliance checks to procurement readiness and enterprise controls.",
            "Adds a venture finance model and pilot pipeline, making the startup case measurable.",
            "Adds continuous assurance monitoring so trust controls are checked after every batch run.",
            "Adds a system-of-record event ledger for future SaaS auditability.",
            "Adds BCF-like coordination output and semantic revision diffing for actual AEC workflows.",
        ],
        "critical_next_milestones": [
            "Replace demo rules with one professionally reviewed official/authorized rulepack subset.",
            "Run a paid pilot on one real IFC or structured BIM model with a design partner.",
            "Build a minimal Revit/IFC connector around the existing JSON review API.",
            "Add tenant-isolated storage and signed rulepack release workflow before enterprise rollout.",
        ],
    }
    save_json(scorecard, out / "next_level_platform_scorecard_v08.json")

    return {
        "deployment_constraints": procurement,
        "research_cost_model": financial,
        "pilot_pipeline": pipeline,
        "continuous_assurance_monitor": monitor,
        "event_ledger": ledger,
        "semantic_diff": semantic_diff,
        "bcf_like": bcf_like,
        "next_level_scorecard": scorecard,
    }


def monitor_score(monitor: dict[str, Any]) -> float:
    checks = monitor.get("checks", [])
    if not checks:
        return 0.0
    return round(sum(100.0 if c.get("passed") else 50.0 for c in checks) / len(checks), 1)
