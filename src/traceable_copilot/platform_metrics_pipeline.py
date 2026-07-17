"""v0.11 code-first advanced platform output generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .async_orchestrator import build_async_orchestration_plan
from .codebase_metrics import collect_codebase_metrics
from .golden_snapshots import build_golden_snapshot_manifest
from .loader import save_json
from .review_cache import build_review_cache_index
from .rule_conflicts import analyze_rule_conflicts
from .schema_contract import audit_result_contract, build_openapi_contract
from .trace_query import build_trace_query_demo


def write_v11_outputs(*, root: Path, results: dict[str, Any], benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], engineering_scorecard: dict[str, Any], out: Path, rules: list[dict[str, Any]]) -> dict[str, Any]:
    openapi = build_openapi_contract()
    save_json(openapi, out / "openapi_contract_v11.json")

    contract_audit = audit_result_contract(results)
    save_json(contract_audit, out / "result_contract_audit_v11.json")

    async_plan = build_async_orchestration_plan(results, target_concurrency=4)
    save_json(async_plan, out / "async_orchestration_plan_v11.json")

    cache_index = build_review_cache_index(results)
    save_json(cache_index, out / "persistent_review_cache_index_v11.json")

    snapshots = build_golden_snapshot_manifest(results)
    save_json(snapshots, out / "golden_snapshot_manifest_v11.json")

    trace_query = build_trace_query_demo(results)
    save_json(trace_query, out / "trace_query_demo_v11.json")

    rule_conflicts = analyze_rule_conflicts(rules)
    save_json(rule_conflicts, out / "rule_conflict_static_analysis_v11.json")

    code_metrics = collect_codebase_metrics(root)
    save_json(code_metrics, out / "codebase_metrics.json")

    scorecard = build_v11_scorecard(
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrails,
        engineering_scorecard=engineering_scorecard,
        contract_audit=contract_audit,
        async_plan=async_plan,
        cache_index=cache_index,
        snapshots=snapshots,
        rule_conflicts=rule_conflicts,
        code_metrics=code_metrics,
    )
    save_json(scorecard, out / "v11_technical_platform_scorecard.json")

    return {
        "openapi_contract": openapi,
        "contract_audit": contract_audit,
        "async_plan": async_plan,
        "cache_index": cache_index,
        "snapshots": snapshots,
        "trace_query": trace_query,
        "rule_conflicts": rule_conflicts,
        "code_metrics": code_metrics,
        "scorecard": scorecard,
    }


def build_v11_scorecard(*, benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], engineering_scorecard: dict[str, Any], contract_audit: dict[str, Any], async_plan: dict[str, Any], cache_index: dict[str, Any], snapshots: dict[str, Any], rule_conflicts: dict[str, Any], code_metrics: dict[str, Any]) -> dict[str, Any]:
    contract_score = float(contract_audit.get("finding_contract_pass_rate", 0) or 0) * 100
    async_score = min(100.0, float(async_plan.get("estimated_speedup", 1) or 1) * 35)
    cache_score = float(cache_index.get("reuse_eligibility_rate", 0) or 0) * 100
    snapshot_score = 100.0 if snapshots.get("snapshot_count", 0) else 0.0
    conflict_score = 100.0 if rule_conflicts.get("static_analysis_status") == "pass" else 75.0
    code_score = float(code_metrics.get("v11_assessment", {}).get("engineering_depth_score", 0) or 0)
    score = round(
        float(benchmark.get("rule_recall", 0) or 0) * 100 * 0.08
        + float(benchmark.get("rule_precision", 0) or 0) * 100 * 0.07
        + float(conformance.get("portfolio_traceability_score", 0) or 0) * 0.08
        + float(guardrails.get("average_grounding_score", 0) or 0) * 0.08
        + float(engineering_scorecard.get("overall_score", 0) or 0) * 0.14
        + contract_score * 0.13
        + async_score * 0.08
        + cache_score * 0.08
        + snapshot_score * 0.08
        + conflict_score * 0.08
        + code_score * 0.10,
        1,
    )
    return {
        "scorecard_version": "v0.11-technical-platform-hardening",
        "overall_score": score,
        "status": "production_architecture_pilot_ready" if score >= 90 else "advanced_but_needs_hardening",
        "new_code_first_capabilities": [
            "Contract-first API and response-schema audit.",
            "Async orchestration model with bounded concurrency and trace spans.",
            "Content-addressed persistent review-cache strategy.",
            "Golden snapshot regression manifest for deterministic CI gates.",
            "Safe trace-query language over review findings.",
            "Static rulepack conflict/redundancy analyzer.",
            "Repository codebase metrics for technical due diligence.",
        ],
        "component_scores": {
            "contract_score": round(contract_score, 1),
            "async_score": round(async_score, 1),
            "cache_score": round(cache_score, 1),
            "snapshot_score": round(snapshot_score, 1),
            "rule_conflict_score": round(conflict_score, 1),
            "codebase_depth_score": round(code_score, 1),
            "v10_engineering_score": engineering_scorecard.get("overall_score"),
        },
        "next_engineering_frontier": [
            "Persist review cache in SQLite/PostgreSQL with migration tests.",
            "Generate client SDKs from the OpenAPI contract.",
            "Add real contract tests against FastAPI routes.",
            "Add property-based tests for graph and policy-VM invariants.",
            "Add IFC GUID round-trip tests once real BIM files are available.",
        ],
    }
