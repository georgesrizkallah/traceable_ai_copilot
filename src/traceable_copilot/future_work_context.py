"""v0.16 market-frontier and product gap intelligence.

The goal is not to claim the prototype has already defeated enterprise products.
It defines the frontier dimensions CodeTrace AI should target to be meaningfully
better than generic AEC AI assistants, early design optioneering tools, and
closed ecosystem dashboards.
"""

from __future__ import annotations

from typing import Any

from .rag_corpus import stable_hash


FRONTIER_CAPABILITIES: list[dict[str, Any]] = [
    {
        "capability_id": "F01",
        "name": "Rule-engine-first compliance decisions",
        "why_it_matters": "Compliance decisions must be deterministic, reviewable, and repeatable, not LLM guesses.",
        "codetrace_status": "implemented",
        "target_moat": "deterministic checks + RAG evidence layer",
    },
    {
        "capability_id": "F02",
        "name": "Clause-grounded RAG with citation contracts",
        "why_it_matters": "Every explanation should be backed by a retrievable source chunk and a rule reference.",
        "codetrace_status": "implemented",
        "target_moat": "citation graph + span contract + safety scans",
    },
    {
        "capability_id": "F03",
        "name": "BIM element traceability",
        "why_it_matters": "AEC users need to know exactly which room, door, corridor, exit, or model element triggered a finding.",
        "codetrace_status": "implemented",
        "target_moat": "finding-to-element GUID ledger",
    },
    {
        "capability_id": "F04",
        "name": "Multi-corpus jurisdiction overlays",
        "why_it_matters": "Commercial compliance products need rulepacks that can vary by market, client, and design stage.",
        "codetrace_status": "implemented_v16",
        "target_moat": "versioned corpus diff + overlay conflict detection",
    },
    {
        "capability_id": "F05",
        "name": "Clause-to-rule compiler draft lane",
        "why_it_matters": "Rulepack creation is the bottleneck. The system should draft rule candidates while keeping human approval mandatory.",
        "codetrace_status": "implemented_v16",
        "target_moat": "human-reviewed policy compiler workflow",
    },
    {
        "capability_id": "F06",
        "name": "RAG evidence lattice",
        "why_it_matters": "Auditors need a dense support structure linking projects, elements, findings, clauses, chunks, and hashes.",
        "codetrace_status": "implemented_v16",
        "target_moat": "auditable graph/lattice rather than chatbot transcript",
    },
    {
        "capability_id": "F07",
        "name": "Connector-native architecture",
        "why_it_matters": "To compete with platform vendors, the system must connect to IFC, BCF, APS/AEC data models, and MCP-style agent tools.",
        "codetrace_status": "implemented_contracts",
        "target_moat": "open integration layer that can sit across ecosystems",
    },
    {
        "capability_id": "F08",
        "name": "Continuous code-change monitoring",
        "why_it_matters": "A serious compliance platform must know when source text or rulepacks changed and which findings are affected.",
        "codetrace_status": "implemented_v16",
        "target_moat": "source-diff-to-finding impact map",
    },
]

MARKET_PRODUCTS: list[dict[str, Any]] = [
    {
        "product": "Autodesk Forma / Autodesk AI",
        "public_positioning": "Early design, AI-assisted workflows, project-data assistant, Forma APIs, AEC Data Model, MCP-style tool connectivity.",
        "likely_strengths": ["ecosystem reach", "cloud data access", "design optioneering", "enterprise trust"],
        "gap_codetrace_targets": ["compliance-specific citation graph", "rulepack compiler", "deterministic finding ledger"],
    },
    {
        "product": "Autodesk / partner Forma code extensions",
        "public_positioning": "Custom extensions can connect zoning/compliance checks to Forma option studies.",
        "likely_strengths": ["real-time design feedback", "native Forma workflow", "zoning-specific option checks"],
        "gap_codetrace_targets": ["multi-jurisdiction rulepack lifecycle", "RAG evidence contracts", "model-independent audit system"],
    },
    {
        "product": "Big-tech general AI copilots",
        "public_positioning": "General assistants and agent frameworks for documents, search, summarization, and workflow automation.",
        "likely_strengths": ["LLM quality", "enterprise deployment", "productivity workflows"],
        "gap_codetrace_targets": ["AEC-specific BIM semantics", "deterministic compliance checks", "source-to-finding traceability"],
    },
    {
        "product": "Traditional BIM/model checking tools",
        "public_positioning": "Model checking, clash detection, information requirements, issue management, and BIM QA.",
        "likely_strengths": ["BIM integration", "rules and checks", "coordination workflow"],
        "gap_codetrace_targets": ["RAG citation layer", "clause-to-rule compiler", "startup-grade rulepack integration_context"],
    },
]


def build_frontier_matrix() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for cap in FRONTIER_CAPABILITIES:
        rows.append({
            **cap,
            "market_gap_hypothesis": "CodeTrace should compete on traceability, rulepack governance, and cross-ecosystem evidence rather than on generic design generation.",
            "proof_artifact": _proof_for_capability(cap["capability_id"]),
        })
    implemented = sum(1 for r in rows if str(r["codetrace_status"]).startswith("implemented"))
    return {
        "matrix_version": "v0.16-market-frontier",
        "positioning_caveat": "This is a strategic/technical frontier matrix, not proof of market superiority. Real superiority requires external pilots and head-to-head benchmarks.",
        "market_products_considered": MARKET_PRODUCTS,
        "frontier_capabilities": rows,
        "implemented_frontier_capabilities": implemented,
        "frontier_capability_count": len(rows),
        "frontier_implementation_ratio": round(implemented / max(len(rows), 1), 4),
        "matrix_hash": stable_hash({"rows": rows, "products": MARKET_PRODUCTS}, 20),
    }


def _proof_for_capability(capability_id: str) -> list[str]:
    mapping = {
        "F01": ["rule_engine.py", "benchmark_evaluation.json"],
        "F02": ["rag_pipeline.py", "v15_answer_citation_contract.json"],
        "F03": ["guid_traceability.py", "guid_traceability_audit_v12.json"],
        "F04": ["multi_corpus_rag.py", "v16_multi_corpus_diff.json"],
        "F05": ["clause_rule_compiler.py", "v16_clause_to_rule_candidates.json"],
        "F06": ["evidence_lattice.py", "v16_evidence_lattice.json"],
        "F07": ["agentic_bim_os.py", "v16_connector_manifest.json"],
        "F08": ["multi_corpus_rag.py", "v16_source_change_impact.json"],
    }
    return mapping.get(capability_id, [])
