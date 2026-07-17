"""Command-line interface for the traceable copilot prototype."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .assumptions import infer_assumptions
from .conformance import portfolio_conformance
from .floorplan_extractor import extract_design_from_floorplan
from .llm_explainer import LlmConfig, select_explainer
from .rag_corpus import build_rag_corpus
from .rag_index import build_hybrid_index
from .evaluate import evaluate_expected_findings
from .executive_dashboard import build_executive_dashboard
from .ids_exporter import rules_to_ids_like_xml
from .lifecycle import compare_reviews
from .loader import load_json, save_json
from .portfolio import aggregate_portfolio
from .provenance import build_review_manifest
from .remediation import enrich_with_remediation
from .report import build_markdown_report, write_html_report, write_markdown_report
from .retrieval import ClauseRetriever
from .review_feedback import summarize_feedback
from .risk import portfolio_summary
from .impact_estimation import build_roi_model
from .rule_engine import run_checks, summarize_findings
from .sarif_exporter import write_sarif_like
from .tickets import findings_to_tickets, write_ticket_csv
from .validation import validate_design_case, validate_rulepack
from .pilot_feedback_workflow import build_pilot_feedback_dashboard
from .policy_dsl import build_policy_coverage_matrix
from .release_gates import build_release_gate_scorecard
from .scenario import simulate_scenarios
from .waiver import analyze_waiver_register

from .adversarial import run_adversarial_suite
from .assurance_case import build_assurance_case
from .guardrails import build_guardrail_audit
from .integration_manifest import build_integration_manifest
from .adoption_context import build_adoption_readiness
from .ontology import build_ontology_map
from .rulepack_lifecycle import build_rulepack_lifecycle_plan
from .uncertainty import analyze_uncertainty
from .rulepack_pipeline import write_v07_outputs
from .assurance_pipeline import write_v08_outputs
from .governance_pipeline import write_v09_outputs
from .review_pipeline import write_v10_outputs
from .platform_metrics_pipeline import write_v11_outputs
from .hardening_pipeline import write_v12_outputs
from .delivery_pipeline import write_v13_outputs
from .rag_engine_pipeline import write_v14_outputs
from .rag_platform_pipeline import write_v15_outputs
from .evidence_pipeline import write_v16_outputs


def _attach_grounded_explanations(
    enriched: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    clauses: list[dict[str, Any]],
    backend: str,
    *,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Attach a retrieval-grounded natural-language explanation to each finding.

    ``backend`` is one of 'deterministic', 'llm', or 'auto'. The 'llm' / 'auto'
    paths only call a model when ANTHROPIC_API_KEY is set; otherwise they fall
    back to the deterministic template. Either way every explanation carries its
    citations and groundedness score, so traceability is preserved.
    """
    index = build_hybrid_index(build_rag_corpus(rules, clauses))
    explainer = select_explainer(index, backend=backend, config=LlmConfig())
    selected = enriched if limit is None else enriched[:limit]
    for finding in selected:
        explanation = explainer.explain(finding)
        explanation.setdefault("generation_backend", "deterministic_template")
        finding["explanation"] = explanation
    return enriched


def review_case(
    case_path: str,
    rules_path: str,
    clauses_path: str,
    out_path: str | None = None,
    occupancy_profile_path: str | None = None,
    *,
    from_floorplan: bool = False,
    explainer_backend: str | None = None,
) -> dict[str, Any]:
    design = extract_design_from_floorplan(load_json(case_path)) if from_floorplan else load_json(case_path)
    rules = load_json(rules_path)
    clauses = load_json(clauses_path)
    occupancy_profile = load_json(occupancy_profile_path) if occupancy_profile_path else None

    retriever = ClauseRetriever(clauses)
    raw_findings = run_checks(design, rules, occupancy_profile=occupancy_profile)
    enriched = enrich_with_remediation([retriever.attach_clause(f) for f in raw_findings])
    if explainer_backend:
        enriched = _attach_grounded_explanations(enriched, rules, clauses, explainer_backend)
    summary = summarize_findings(enriched)
    assumptions = infer_assumptions(design)
    review_manifest = build_review_manifest(design=design, rules=rules, clauses=clauses, findings=enriched)
    design_validation = validate_design_case(design)
    rulepack_validation = validate_rulepack(rules, clauses)

    result = {
        "project": design.get("project", {}),
        "summary": summary,
        "assumptions": assumptions,
        "validation": {
            "design": design_validation,
            "rulepack": rulepack_validation,
        },
        "review_manifest": review_manifest,
        "findings": enriched,
    }

    if out_path:
        report_md = build_markdown_report(
            design,
            enriched,
            assumptions=assumptions,
            summary=summary,
            review_manifest=review_manifest,
        )
        md_path = write_markdown_report(report_md, out_path)
        save_json(result, str(Path(out_path).with_suffix(".json")))
        write_html_report(report_md, str(md_path.with_suffix(".html")))
        write_sarif_like(enriched, str(md_path.with_suffix(".sarif-like.json")), project=design.get("project", {}))
        write_ticket_csv(findings_to_tickets(enriched, design.get("project", {})), str(md_path.with_suffix(".tickets.csv")))

    return result


def _maybe_write_revision_delta(
    *,
    cases_dir: str,
    rules_path: str,
    clauses_path: str,
    out: Path,
    occupancy_profile_path: str | None,
    results: dict[str, Any],
) -> None:
    revised_path = Path(cases_dir).parent / "cases_revised" / "case_10_mixed_use_high_risk_revision_a.json"
    original_name = "case_10_mixed_use_high_risk.json"
    if not revised_path.exists() or original_name not in results:
        return
    revised_report_path = out / f"{revised_path.stem}_report.md"
    revised = review_case(str(revised_path), rules_path, clauses_path, str(revised_report_path), occupancy_profile_path)
    delta = compare_reviews(results[original_name], revised)
    before = results[original_name].get("summary", {})
    after = revised.get("summary", {})
    delta["business_summary"] = {
        "before_total_risk_score": before.get("total_risk_score"),
        "after_total_risk_score": after.get("total_risk_score"),
        "risk_score_reduction": round(float(before.get("total_risk_score", 0) or 0) - float(after.get("total_risk_score", 0) or 0), 1),
        "before_p1_count": before.get("by_priority", {}).get("P1", 0),
        "after_p1_count": after.get("by_priority", {}).get("P1", 0),
    }
    save_json(delta, out / "case_10_revision_delta.json")


def batch_review(
    cases_dir: str,
    rules_path: str,
    clauses_path: str,
    out_dir: str,
    occupancy_profile_path: str | None = None,
    expected_path: str | None = None,
) -> dict[str, Any]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict[str, Any]] = {}
    for case_path in sorted(Path(cases_dir).glob("*.json")):
        report_path = out / f"{case_path.stem}_report.md"
        results[case_path.name] = review_case(
            str(case_path), rules_path, clauses_path, str(report_path), occupancy_profile_path
        )
    if expected_path:
        evaluation = evaluate_expected_findings(results, load_json(expected_path))
        save_json(evaluation, out / "benchmark_evaluation.json")
        results["_benchmark_evaluation"] = evaluation

    portfolio = aggregate_portfolio(results)
    save_json(portfolio, out / "portfolio_analytics.json")

    conformance = portfolio_conformance(results)
    save_json(conformance, out / "traceability_conformance.json")

    roi = build_roi_model()
    save_json(roi, out / "pilot_roi_model.json")

    benchmark = results.get("_benchmark_evaluation", {})
    dashboard = build_executive_dashboard(portfolio=portfolio, benchmark=benchmark, conformance=conformance, roi=roi)
    save_json(dashboard, out / "executive_dashboard.json")

    rules = load_json(rules_path)
    clauses = load_json(clauses_path)
    rulepack_validation = validate_rulepack(rules, clauses)
    save_json(rulepack_validation, out / "rulepack_validation.json")
    rules_to_ids_like_xml(rules, out / "ids_like_rules_export.xml")

    policy_matrix = build_policy_coverage_matrix(rules)
    save_json(policy_matrix, out / "policy_coverage_matrix.json")

    release_gate = build_release_gate_scorecard(
        rulepack_validation=rulepack_validation,
        benchmark=benchmark,
        conformance=conformance,
        portfolio=portfolio,
    )
    save_json(release_gate, out / "release_gate_scorecard.json")

    feedback_summary = {}
    feedback_path = Path(cases_dir).parent / "sample_feedback.json"
    if feedback_path.exists():
        feedback_summary = summarize_feedback(load_json(feedback_path))
        save_json(feedback_summary, out / "feedback_analytics.json")

    scenario_twin = {}
    scenario_plan_path = Path(cases_dir).parent / "scenario_plan.json"
    scenario_base_path = Path(cases_dir) / "case_10_mixed_use_high_risk.json"
    if scenario_plan_path.exists() and scenario_base_path.exists():
        scenario_output = simulate_scenarios(
            design=load_json(scenario_base_path),
            rules=rules,
            clauses=clauses,
            scenarios=load_json(scenario_plan_path),
            occupancy_profile=load_json(occupancy_profile_path) if occupancy_profile_path else None,
        )
        scenario_twin = scenario_output
        save_json(scenario_output, out / "scenario_risk_twin.json")

    waiver_path = Path(cases_dir).parent / "waiver_register.json"
    if waiver_path.exists():
        save_json(analyze_waiver_register(results, load_json(waiver_path), today="2026-06-16"), out / "waiver_register_analysis.json")

    pilot_feedback_workflow = build_pilot_feedback_dashboard(
        roi=roi,
        feedback=feedback_summary,
        portfolio=portfolio,
        release_gate=release_gate,
    )
    save_json(pilot_feedback_workflow, out / "pilot_feedback_dashboard.json")

    # v0.6 advanced platform outputs
    uncertainty = analyze_uncertainty(results)
    save_json(uncertainty, out / "uncertainty_analysis.json")

    guardrail_audit = build_guardrail_audit(results)
    save_json(guardrail_audit, out / "grounded_ai_guardrail_audit.json")

    rulepack_lifecycle = build_rulepack_lifecycle_plan(rules, clauses)
    save_json(rulepack_lifecycle, out / "rulepack_lifecycle_plan.json")

    assurance_case = build_assurance_case(
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrail_audit,
        rulepack_lifecycle=rulepack_lifecycle,
        uncertainty=uncertainty,
    )
    save_json(assurance_case, out / "pilot_assurance_case.json")

    market_readiness = build_adoption_readiness(roi=roi, release_gate=release_gate, pilot_feedback_workflow=pilot_feedback_workflow)
    save_json(market_readiness, out / "adoption_readiness_score.json")

    integration_manifest = build_integration_manifest()
    save_json(integration_manifest, out / "integration_manifest.json")

    ontology_case_path = Path(cases_dir) / "case_10_mixed_use_high_risk.json"
    adversarial_suite = {}
    if ontology_case_path.exists():
        save_json(build_ontology_map(load_json(ontology_case_path)), out / "ontology_mapping_case_10.json")
        adversarial_suite = run_adversarial_suite(
            base_design=load_json(ontology_case_path),
            rules=rules,
            clauses=clauses,
            occupancy_profile=load_json(occupancy_profile_path) if occupancy_profile_path else None,
        )
        save_json(adversarial_suite, out / "adversarial_stress_suite.json")

    # v0.7 advanced complexity outputs
    write_v07_outputs(
        root=Path(cases_dir).parents[1],
        results=results,
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrail_audit,
        uncertainty=uncertainty,
        release_gate=release_gate,
        lifecycle_plan=rulepack_lifecycle,
        out=out,
    )

    # v0.8 next-level optimization outputs
    v08_outputs = write_v08_outputs(
        root=Path(cases_dir).parents[1],
        results=results,
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrail_audit,
        uncertainty=uncertainty,
        release_gate=release_gate,
        roi=roi,
        integration_manifest=integration_manifest,
        out=out,
    )

    # v0.9 advanced platform outputs
    write_v09_outputs(
        root=Path(cases_dir).parents[1],
        results=results,
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrail_audit,
        uncertainty=uncertainty,
        assurance_case=assurance_case,
        adversarial=adversarial_suite,
        scenario_twin=scenario_twin,
        procurement=v08_outputs.get("deployment_constraints", {}),
        monitor=v08_outputs.get("continuous_assurance_monitor", {}),
        research_cost_model=v08_outputs.get("research_cost_model", {}),
        pilot_pipeline=v08_outputs.get("pilot_pipeline", {}),
        out=out,
    )

    # v0.10 code/scripting-caliber outputs
    v10_outputs = write_v10_outputs(
        root=Path(cases_dir).parents[1],
        results=results,
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrail_audit,
        out=out,
        rules=rules,
        clauses=clauses,
        occupancy_profile=load_json(occupancy_profile_path) if occupancy_profile_path else None,
    )

    # v0.11 technical platform-hardening outputs
    v11_outputs = write_v11_outputs(
        root=Path(cases_dir).parents[1],
        results=results,
        benchmark=benchmark,
        conformance=conformance,
        guardrails=guardrail_audit,
        engineering_scorecard=v10_outputs.get("engineering_scorecard", {}),
        out=out,
        rules=rules,
    )

    # v0.12 code-hardening / next-frontier outputs
    v12_outputs = write_v12_outputs(
        root=Path(cases_dir).parents[1],
        cases_dir=Path(cases_dir),
        results=results,
        benchmark=benchmark,
        v11_scorecard=v11_outputs.get("scorecard", {}),
        out=out,
        rules=rules,
        occupancy_profile=load_json(occupancy_profile_path) if occupancy_profile_path else None,
    )

    # v0.13 full-semester technical program outputs
    v13_outputs = write_v13_outputs(
        root=Path(cases_dir).parents[1],
        cases_dir=Path(cases_dir),
        results=results,
        rules=rules,
        occupancy_profile=load_json(occupancy_profile_path) if occupancy_profile_path else None,
        out=out,
        v12_scorecard=v12_outputs.get("scorecard", {}),
    )

    # v0.14 RAG-max optimization outputs
    write_v14_outputs(
        root=Path(cases_dir).parents[1],
        results=results,
        rules=rules,
        clauses=clauses,
        out=out,
    )

    # v0.15 platform-grade RAG outputs
    write_v15_outputs(
        root=Path(cases_dir).parents[1],
        results=results,
        rules=rules,
        clauses=clauses,
        out=out,
    )

    # v0.16 frontier-grade RAG / competitive leap outputs
    write_v16_outputs(
        root=Path(cases_dir).parents[1],
        results=results,
        rules=rules,
        clauses=clauses,
        out=out,
    )

    _maybe_write_revision_delta(
        cases_dir=cases_dir,
        rules_path=rules_path,
        clauses_path=clauses_path,
        out=out,
        occupancy_profile_path=occupancy_profile_path,
        results=results,
    )

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run traceable AEC design-risk review on a JSON case or benchmark folder.")
    parser.add_argument("--case", help="Path to one design case JSON")
    parser.add_argument("--floorplan", help="Path to a vector floor-plan JSON (extract geometry, then review)")
    parser.add_argument(
        "--explainer-backend",
        choices=["deterministic", "llm", "auto"],
        default=None,
        help="Attach retrieval-grounded explanations to findings (single-case mode). "
        "'llm'/'auto' use ANTHROPIC_API_KEY when present; otherwise fall back to the template.",
    )
    parser.add_argument("--cases-dir", default=None, help="Batch review all JSON cases in a directory")
    parser.add_argument("--rules", default="data/rules.json", help="Path to rule JSON")
    parser.add_argument("--clauses", default="data/clause_bank.json", help="Path to clause bank JSON")
    parser.add_argument("--occupancy-profile", default="data/occupancy_profiles.json", help="Path to occupancy profile JSON")
    parser.add_argument("--expected", default="data/benchmark_expected.json", help="Optional benchmark expectation JSON")
    parser.add_argument("--out", default=None, help="Markdown report path for a single case")
    parser.add_argument("--out-dir", default="outputs", help="Output directory for batch mode")
    args = parser.parse_args()

    if args.cases_dir:
        result = batch_review(args.cases_dir, args.rules, args.clauses, args.out_dir, args.occupancy_profile, args.expected)
    elif args.floorplan:
        result = review_case(
            args.floorplan, args.rules, args.clauses, args.out, args.occupancy_profile,
            from_floorplan=True, explainer_backend=args.explainer_backend,
        )
    elif args.case:
        result = review_case(
            args.case, args.rules, args.clauses, args.out, args.occupancy_profile,
            explainer_backend=args.explainer_backend,
        )
    else:
        parser.error("Provide --case, --floorplan, or --cases-dir")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
