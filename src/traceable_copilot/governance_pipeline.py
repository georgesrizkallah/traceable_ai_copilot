"""v0.9 next-advanced platform output generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .research_resource_plan import build_research_resource_plan
from .design_option_optimizer import build_design_option_optimizer
from .enterprise_api import build_enterprise_api_contract
from .evidence_pack import build_evidence_pack
from .loader import load_json, save_json
from .model_risk_management import build_model_risk_management


def _score_monitor(monitor: dict[str, Any]) -> float:
    checks = monitor.get("checks", []) if isinstance(monitor, dict) else []
    if not checks:
        return 0.0
    return round(sum(100 if c.get("passed") else 50 for c in checks) / len(checks), 1)


def write_v09_outputs(*, root: Path, results: dict[str, Any], benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], uncertainty: dict[str, Any], assurance_case: dict[str, Any], adversarial: dict[str, Any], scenario_twin: dict[str, Any], procurement: dict[str, Any], monitor: dict[str, Any], research_cost_model: dict[str, Any], pilot_pipeline: dict[str, Any], out: Path) -> dict[str, Any]:
    api_contract = build_enterprise_api_contract()
    save_json(api_contract, out / "enterprise_api_contract_v09.json")

    evidence_pack = build_evidence_pack(
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrails,
        procurement=procurement,
        monitor=monitor,
        assurance_case=assurance_case,
    )
    save_json(evidence_pack, out / "pilot_certification_evidence_pack_v09.json")

    model_risk = build_model_risk_management(guardrails=guardrails, uncertainty=uncertainty, adversarial=adversarial)
    save_json(model_risk, out / "model_risk_management.json")

    option_optimizer = build_design_option_optimizer(scenario_twin=scenario_twin)
    save_json(option_optimizer, out / "design_option_optimizer.json")

    research_resource_plan = build_research_resource_plan(research_cost_model=research_cost_model, pilot_pipeline=pilot_pipeline)
    save_json(research_resource_plan, out / "research_resource_plan_report_v09.json")

    final_score = round(
        float(conformance.get("portfolio_traceability_score", 0) or 0) * 0.15
        + float(guardrails.get("average_grounding_score", 0) or 0) * 0.15
        + float(procurement.get("overall_score", 0) or 0) * 0.15
        + _score_monitor(monitor) * 0.10
        + float(model_risk.get("readiness_score", 0) or 0) * 0.15
        + (100 if evidence_pack.get("decision") == "ready_for_controlled_design_partner_pilot" else 70) * 0.15
        + min(100, api_contract.get("endpoint_count", 0) * 10) * 0.05
        + (100 if option_optimizer.get("recommended_option") else 60) * 0.10,
        1,
    )
    board_packet = {
        "packet_version": "v0.9-board-and-incubator-readiness",
        "overall_score": final_score,
        "status": "advanced_pilot_and_incubator_ready" if final_score >= 90 else "strong_pilot_candidate_with_controls",
        "board_message": "CodeTrace AI has moved from a prototype into a controlled pilot architecture with API contracts, evidence packs, model-risk management, capital planning, and design-option intelligence.",
        "top_assets": [
            "enterprise_api_contract_v09.json",
            "pilot_certification_evidence_pack_v09.json",
            "model_risk_management.json",
            "design_option_optimizer.json",
            "research_resource_plan_report_v09.json",
        ],
        "non_negotiable_next_step": "Secure one official/professionally reviewed rulepack subset and one real design-partner pilot before presenting commercial accuracy claims.",
        "demo_day_soundbite": "We are building the audit layer between BIM models, building-code risk, and human design decisions.",
    }
    save_json(board_packet, out / "v09_board_readiness_packet.json")

    return {
        "api_contract": api_contract,
        "evidence_pack": evidence_pack,
        "model_risk": model_risk,
        "option_optimizer": option_optimizer,
        "research_resource_plan": research_resource_plan,
        "board_packet": board_packet,
    }
