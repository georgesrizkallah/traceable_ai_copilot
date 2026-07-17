"""Enterprise procurement and security readiness scoring for CodeTrace AI v0.8."""

from __future__ import annotations

from typing import Any


CONTROL_WEIGHTS = {
    "auditability": 18,
    "data_protection": 16,
    "human_oversight": 14,
    "integration_fit": 12,
    "rulepack_governance": 14,
    "availability_plan": 8,
    "legal_positioning": 10,
    "commercial_fit": 8,
}


def build_deployment_constraints(*, conformance: dict[str, Any], guardrails: dict[str, Any], release_gate: dict[str, Any], integration_manifest: dict[str, Any], roi: dict[str, Any]) -> dict[str, Any]:
    trace_score = float(conformance.get("portfolio_traceability_score", 0) or 0)
    grounding_score = float(guardrails.get("average_grounding_score", 0) or 0)
    release_status = str(release_gate.get("overall_status", "unknown"))
    integrations = integration_manifest.get("integrations", []) or integration_manifest.get("planned_integrations", []) or []
    roi_multiple = float((roi.get("outputs") or {}).get("roi_multiple", 0) or 0)

    controls = [
        {
            "domain": "auditability",
            "status": "ready" if trace_score >= 95 else "needs_hardening",
            "score": min(100.0, trace_score),
            "evidence": "Evidence hashes, stable review IDs, manifest hashes, SARIF-like exports, and traceability conformance outputs.",
        },
        {
            "domain": "data_protection",
            "status": "pilot_ready",
            "score": 82.0,
            "evidence": "Recommended deployment is private workspace / tenant-isolated pilot with no model training on customer data by default.",
        },
        {
            "domain": "human_oversight",
            "status": "ready",
            "score": 92.0,
            "evidence": "Waiver register, reviewer feedback analytics, advisory-only positioning, and human-required P1/P2 workflow.",
        },
        {
            "domain": "integration_fit",
            "status": "pilot_ready" if len(integrations) >= 3 else "needs_connectors",
            "score": min(100.0, 55 + len(integrations) * 9),
            "evidence": "IFC-first architecture, API, CSV/SARIF-like issue exports, and future BCF/Revit/CDE connectors.",
        },
        {
            "domain": "rulepack_governance",
            "status": "pilot_ready" if release_status in {"green", "amber"} else "needs_validation",
            "score": 88.0 if release_status == "green" else 74.0,
            "evidence": "Rulepack validation, lifecycle plan, DSL compiler, static analyzer, and integration_context catalog.",
        },
        {
            "domain": "availability_plan",
            "status": "prototype_defined",
            "score": 70.0,
            "evidence": "FastAPI/Streamlit demo is packaged; production plan requires managed database, object storage, queue, monitoring, and backups.",
        },
        {
            "domain": "legal_positioning",
            "status": "ready_for_advisory_pilot",
            "score": 86.0,
            "evidence": "Product states that outputs are early design-risk review aids, not final legal certification.",
        },
        {
            "domain": "commercial_fit",
            "status": "strong" if roi_multiple >= 3 else "needs_pricing_validation",
            "score": min(100.0, 60 + roi_multiple * 8),
            "evidence": "Pilot ROI model and customer success dashboard connect technical review savings to buyer value.",
        },
    ]

    weighted = 0.0
    for c in controls:
        weighted += c["score"] * CONTROL_WEIGHTS[c["domain"]] / 100
    status = "enterprise_pilot_ready" if weighted >= 85 else "controlled_pilot_ready" if weighted >= 72 else "not_ready"

    return {
        "readiness_model": "deployment_constraints_v0.8",
        "overall_score": round(weighted, 1),
        "overall_status": status,
        "red_flags": [c for c in controls if c["score"] < 75],
        "controls": controls,
        "procurement_answer_bank": [
            {"question": "Does the system make final code determinations?", "answer": "No. It provides traceable early-stage design-risk findings for professional review."},
            {"question": "Can every issue be traced to evidence?", "answer": "Yes. Findings include rule IDs, clause references, measured values, evidence hashes, and review manifests."},
            {"question": "Can customers bring their own rulepacks?", "answer": "Yes in the product roadmap. v0.8 simulates governed rulepack lifecycle, compiler validation, and tenant entitlements."},
            {"question": "Does AI override deterministic checks?", "answer": "No. AI explanation is bounded by deterministic findings and grounding guardrails."},
        ],
        "recommended_next_controls": [
            "Add tenant-isolated object storage and encrypted database for production pilots.",
            "Create a signed commercial rulepack approval workflow with professional reviewers.",
            "Add BCF issue export and Revit add-in proof-of-concept for customer pilots.",
        ],
    }
