"""v0.16 connector-native agentic BIM operating system contracts."""

from __future__ import annotations

from typing import Any

from .rag_corpus import stable_hash


def build_connector_manifest() -> dict[str, Any]:
    connectors = [
        {
            "connector_id": "ifc_local_ingest",
            "type": "open_standard",
            "purpose": "Read IFC files and map IfcSpace/IfcDoor metadata into CodeTrace design cases.",
            "status": "prototype_stub_available",
            "writeback": False,
        },
        {
            "connector_id": "bcf_issue_export",
            "type": "open_standard_like",
            "purpose": "Export findings as BIM coordination topics for downstream review.",
            "status": "prototype_available",
            "writeback": True,
        },
        {
            "connector_id": "aps_aec_data_model_adapter",
            "type": "cloud_api_contract",
            "purpose": "Future GraphQL adapter for granular cloud model elements and parameters.",
            "status": "contract_defined_no_credentials_required",
            "writeback": False,
        },
        {
            "connector_id": "forma_extension_adapter",
            "type": "design_cloud_extension_contract",
            "purpose": "Future Forma extension workflow for early option review and risk overlays.",
            "status": "contract_defined",
            "writeback": True,
        },
        {
            "connector_id": "mcp_server_manifest",
            "type": "agent_tool_protocol_contract",
            "purpose": "Expose CodeTrace tools to controlled AI agents with explicit tool schemas and budgets.",
            "status": "manifest_generated_v16",
            "writeback": True,
        },
    ]
    tools = [
        _tool("codetrace.review_design", "Run deterministic review on a structured design case.", ["design_case", "rulepack_id"], ["review_id", "findings", "manifest"]),
        _tool("codetrace.query_clause_evidence", "Run RAG retrieval against approved compliance corpus.", ["query", "corpus_id"], ["answer", "citations", "retrieval_trace"]),
        _tool("codetrace.explain_finding", "Return grounded explanation for one finding.", ["review_id", "finding_id"], ["explanation", "citations", "evidence_hash"]),
        _tool("codetrace.diff_revisions", "Compare two design reviews and identify risk burn-down.", ["baseline_review_id", "candidate_review_id"], ["resolved", "introduced", "residual"]),
        _tool("codetrace.export_bcf", "Export findings as coordination topics.", ["review_id"], ["bcf_package_uri", "topic_count"]),
    ]
    return {
        "manifest_version": "v0.16-agentic-bim-os",
        "connectors": connectors,
        "tool_contracts": tools,
        "governance": {
            "agent_cannot_certify_compliance": True,
            "write_actions_require_human_approval": True,
            "tool_budget_required": True,
            "identity_scoped_execution_required": True,
            "audit_event_required_for_every_tool_call": True,
        },
        "manifest_hash": stable_hash({"connectors": connectors, "tools": tools}, 20),
    }


def _tool(name: str, description: str, inputs: list[str], outputs: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputs": inputs,
        "outputs": outputs,
        "safety_constraints": [
            "advisory_only",
            "return_source_citations_where_applicable",
            "no_unapproved_writeback",
            "log_evidence_hashes",
        ],
        "contract_hash": stable_hash({"name": name, "inputs": inputs, "outputs": outputs}, 12),
    }
