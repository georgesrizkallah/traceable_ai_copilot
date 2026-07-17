"""v0.10 technical-caliber platform output generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .domain import bind_design_model, model_quality_report
from .egress_network import diagnose_egress_network
from .incremental_review import build_incremental_review_plan
from .loader import load_json, save_json
from .mutation_testing import run_mutation_suite
from .performance_profiler import benchmark_callable
from .plugin_system import build_default_registry, build_execution_dag
from .policy_vm import static_analyze_policies
from .rule_engine import run_checks


def write_v10_outputs(*, root: Path, results: dict[str, Any], benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], out: Path, rules: list[dict[str, Any]], clauses: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    case10_path = root / "data" / "cases" / "case_10_mixed_use_high_risk.json"
    revised_path = root / "data" / "cases_revised" / "case_10_mixed_use_high_risk_revision_a.json"
    case10 = load_json(case10_path) if case10_path.exists() else {}
    revised = load_json(revised_path) if revised_path.exists() else {}

    model = bind_design_model(case10)
    typed_quality = model_quality_report(model)
    save_json(typed_quality, out / "typed_domain_model_quality_v10.json")

    registry = build_default_registry()
    plugin_manifest = registry.manifest()
    save_json(plugin_manifest, out / "plugin_registry_manifest_v10.json")

    execution_dag = build_execution_dag(registry)
    save_json(execution_dag, out / "review_execution_dag_v10.json")

    policy_samples = [
        {"policy_id": "PVM-001", "expression": "area_m2 >= required_area_m2 and use in allowed_uses"},
        {"policy_id": "PVM-002", "expression": "exists(width_m) and width_m >= min_width_m"},
        {"policy_id": "PVM-003", "expression": "__import__('os').system('bad')"},
    ]
    policy_vm = static_analyze_policies(policy_samples)
    save_json(policy_vm, out / "policy_vm_static_analysis_v10.json")

    egress_diagnostics = diagnose_egress_network(case10)
    save_json(egress_diagnostics, out / "egress_network_diagnostics_v10.json")

    incremental_plan = build_incremental_review_plan(case10, revised) if revised else {}
    save_json(incremental_plan, out / "incremental_review_plan_v10.json")

    mutation_suite = run_mutation_suite(case10, rules, clauses, occupancy_profile=occupancy_profile, seeds=12) if case10 else {}
    save_json(mutation_suite, out / "mutation_test_results_v10.json")

    perf = benchmark_callable(lambda: run_checks(case10, rules, occupancy_profile=occupancy_profile), iterations=30) if case10 else {}
    save_json(perf, out / "local_performance_profile_v10.json")

    engineering_score = _engineering_score(
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrails,
        typed_quality=typed_quality,
        plugin_manifest=plugin_manifest,
        policy_vm=policy_vm,
        egress=egress_diagnostics,
        incremental=incremental_plan,
        mutation=mutation_suite,
        perf=perf,
    )
    save_json(engineering_score, out / "engineering_caliber_scorecard_v10.json")

    return {
        "typed_quality": typed_quality,
        "plugin_manifest": plugin_manifest,
        "execution_dag": execution_dag,
        "policy_vm": policy_vm,
        "egress_diagnostics": egress_diagnostics,
        "incremental_plan": incremental_plan,
        "mutation_suite": mutation_suite,
        "performance_profile": perf,
        "engineering_scorecard": engineering_score,
    }


def _engineering_score(*, benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], typed_quality: dict[str, Any], plugin_manifest: dict[str, Any], policy_vm: dict[str, Any], egress: dict[str, Any], incremental: dict[str, Any], mutation: dict[str, Any], perf: dict[str, Any]) -> dict[str, Any]:
    perf_score = 100.0 if float(perf.get("p95_ms", 9999) or 9999) < 25 else 80.0 if float(perf.get("p95_ms", 9999) or 9999) < 100 else 60.0
    score = round(
        float(benchmark.get("rule_recall", 0) or 0) * 100 * 0.12
        + float(benchmark.get("rule_precision", 0) or 0) * 100 * 0.10
        + float(conformance.get("portfolio_traceability_score", 0) or 0) * 0.12
        + float(guardrails.get("average_grounding_score", 0) or 0) * 0.12
        + float(typed_quality.get("quality_score", 0) or 0) * 0.10
        + min(100.0, float(plugin_manifest.get("plugin_count", 0) or 0) * 20) * 0.08
        + (100.0 if int(policy_vm.get("rejected_count", 0) or 0) >= 1 else 60.0) * 0.08
        + float(egress.get("redundancy_score", 0) or 0) * 0.08
        + float(incremental.get("cache_reuse_ratio", 0) or 0) * 100 * 0.08
        + (100.0 if mutation.get("interpretation") == "stable_under_small_schematic_perturbations" else 70.0) * 0.06
        + perf_score * 0.06,
        1,
    )
    return {
        "scorecard_version": "v0.10-code-and-scripting-caliber",
        "overall_score": score,
        "status": "technical_deep_pilot_ready" if score >= 88 else "technically_strong_requires_hardening",
        "code_level_upgrades": [
            "Typed immutable domain model boundary for design inputs.",
            "Safe expression VM for future compliance-as-code rules without Python eval.",
            "Plugin registry and deterministic review execution DAG.",
            "Advanced egress-network diagnostics with redundancy and articulation-point analysis.",
            "Incremental review invalidation plan for BIM/design revisions.",
            "Deterministic mutation test suite and local performance profile.",
        ],
        "component_scores": {
            "typed_model_quality": typed_quality.get("quality_score"),
            "plugin_count": plugin_manifest.get("plugin_count"),
            "policy_vm_rejected_unsafe_expression": policy_vm.get("rejected_count", 0) >= 1,
            "egress_redundancy_score": egress.get("redundancy_score"),
            "incremental_cache_reuse_ratio": incremental.get("cache_reuse_ratio"),
            "mutation_interpretation": mutation.get("interpretation"),
            "performance_p95_ms": perf.get("p95_ms"),
        },
        "next_code_hardening_steps": [
            "Replace dict-based report payloads with exported typed DTOs at API boundaries.",
            "Add persistent review cache keyed by element fingerprints and rulepack hashes.",
            "Add real BCF 2.1 export and IFC GUID mapping when BIM files are available.",
            "Add contract tests against the FastAPI OpenAPI schema.",
            "Add mutation testing to CI with fixed seeds and threshold gates.",
        ],
    }
