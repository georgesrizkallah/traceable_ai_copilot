"""v0.7 advanced platform output generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .agentic_workflow import build_agentic_review_plan
from .research_readiness_scorecard import build_research_readiness_scorecard
from .knowledge_graph import build_compliance_knowledge_graph
from .loader import load_json, save_json
from .integration_context import build_rulepack_integration_context
from .rulepack_compiler import compile_rulepack_dsl
from .sensitivity import analyze_sensitivity
from .tenant_governance import build_tenant_governance


def write_v07_outputs(*, root: Path, results: dict[str, Any], benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], uncertainty: dict[str, Any], release_gate: dict[str, Any], lifecycle_plan: dict[str, Any], out: Path) -> dict[str, Any]:
    rules = load_json(root / "data" / "rules.json")
    clauses = load_json(root / "data" / "clause_bank.json")
    occupancy = load_json(root / "data" / "occupancy_profiles.json")
    jurisdiction_matrix = load_json(root / "data" / "jurisdiction_pack_matrix.json")
    accounts = load_json(root / "data" / "enterprise_accounts.json")
    dsl = load_json(root / "data" / "rulepack_dsl.json")
    case10 = load_json(root / "data" / "cases" / "case_10_mixed_use_high_risk.json")

    knowledge_graph = build_compliance_knowledge_graph(results, clauses)
    save_json(knowledge_graph, out / "compliance_knowledge_graph.json")

    agentic = build_agentic_review_plan(benchmark=benchmark, conformance=conformance, guardrails=guardrails, uncertainty=uncertainty, release_gate=release_gate)
    save_json(agentic, out / "agentic_review_workflow.json")

    compiler = compile_rulepack_dsl(dsl, existing_rules=rules)
    save_json(compiler, out / "rulepack_compiler_static_analysis.json")

    sensitivity = analyze_sensitivity(case10, rules, clauses, occupancy_profile=occupancy)
    save_json(sensitivity, out / "case_10_sensitivity_analysis.json")

    tenant = build_tenant_governance(accounts, jurisdiction_matrix, release_gate)
    save_json(tenant, out / "tenant_governance_model.json")

    integration_context = build_rulepack_integration_context(jurisdiction_matrix, lifecycle_plan)
    save_json(integration_context, out / "rulepack_integration_catalog.json")

    deeptech = build_research_readiness_scorecard(benchmark=benchmark, conformance=conformance, guardrails=guardrails, knowledge_graph=knowledge_graph, sensitivity=sensitivity, tenant_governance=tenant)
    save_json(deeptech, out / "deeptech_readiness_scorecard.json")

    return {
        "knowledge_graph": knowledge_graph,
        "agentic_workflow": agentic,
        "compiler": compiler,
        "sensitivity": sensitivity,
        "tenant_governance": tenant,
        "integration_context": integration_context,
        "research_readiness_scorecard": deeptech,
    }
