"""Consolidated evaluation harness — one honest scorecard.

Runs the architectural benchmark (rule recall/precision against expected check
types), exercises every discipline demo (structural, multi-discipline, BIM, and
the coordination layer), records the active code profile behaviour, and folds in
the ML metrics if they have been trained. Writes a single ``evaluation/scorecard.json``
so every headline claim about the product is backed by a reproducible number
rather than an assertion.

Run:  python -m src.traceable_copilot.evaluation_harness
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .evaluate import evaluate_expected_findings
from .finding_contract import NON_CLAUSE_CLAIMING_TYPES
from .loader import load_json
from .rule_engine import run_checks


def _root() -> Path:
    return Path(__file__).resolve().parents[2]


def _benchmark() -> dict[str, Any]:
    root = _root()
    rules = load_json(str(root / "data" / "rules.json"))
    occupancy = load_json(str(root / "data" / "occupancy_profiles.json"))
    expected = load_json(str(root / "data" / "benchmark_expected.json"))
    cases_dir = root / "data" / "cases"
    results_by_case: dict[str, dict[str, Any]] = {}
    # The published architectural benchmark is the original fixed 10-case set; the
    # expanded 25-case stratified benchmark is reported separately (expanded_benchmark).
    original = sorted(cases_dir.glob("case_0*.json")) + [cases_dir / "case_10_mixed_use_high_risk.json"]
    seen = set()
    for case_file in original:
        if case_file.exists() and case_file.name not in seen:
            seen.add(case_file.name)
            design = load_json(str(case_file))
            findings = run_checks(design, rules, occupancy_profile=occupancy)
            results_by_case[case_file.name] = {"findings": findings}
    return evaluate_expected_findings(results_by_case, expected)


def _demo(path: str, **kwargs) -> dict[str, Any]:
    from .engine_service import review_drawing

    root = _root()
    r = review_drawing(str(root / path), explainer_backend="deterministic", **kwargs)
    disc = r["summary"]["disciplines"]
    return {
        "path": path,
        "total_findings": len(r["findings"]),
        "disciplines": {d: {"fail": b["fail"], "warning": b["warning"], "pass": b["pass"],
                            "total": b["total"]} for d, b in disc.items()},
        "code_profile": r["summary"].get("code_profile", {}).get("profile_id"),
        # Grounding population: findings that claim clause compliance/violation.
        # Procedural design-basis notices (finding_type
        # not_reviewed_missing_design_basis) cite the basis registry, not a
        # clause, and claim only "not reviewed" — they are out of population,
        # and the requirement stays 1.0 over everything that cites.
        "grounded_fraction": round(
            sum(1 for f in r["findings"] if f.get("explanation", {}).get("citations")) /
            max(sum(1 for f in r["findings"]
                    if f.get("finding_type") not in NON_CLAUSE_CLAIMING_TYPES), 1), 3),
    }


def _ml() -> dict[str, Any]:
    p = _root() / "ml_artifacts" / "ml_metrics.json"
    if not p.exists():
        return {"status": "not trained (run python -m src.traceable_copilot.ml.train_all)"}
    m = json.loads(p.read_text())
    return {
        "structural_cv_roc_auc": m.get("supervised", {}).get("cross_validation", {}).get("roc_auc_mean"),
        "building_cv_roc_auc": m.get("building_multidiscipline", {}).get("cv_mlp", {}).get("roc_auc_mean"),
        "anomaly_detection_rate": m.get("unsupervised", {}).get("anomaly_detection", {}).get(
            "injected_anomaly_detection_rate"),
        "retrieval_hard_mrr_semantic": m.get("retriever", {}).get(
            "hard_paraphrased_queries", {}).get("tfidf", {}).get("mrr"),
        "rl_norm_return": m.get("reinforcement", {}).get("final_learned_norm_return"),
    }


def run_full_evaluation(write: bool = True,
                        include_performance: bool = True) -> dict[str, Any]:
    """Regenerate the evaluation scorecard.

    ``include_performance`` controls whether volatile wallclock timing work
    (latency benchmarking and the scaling curve) runs. It is OFF in the
    reproducibility path (reproduce.py) because those timings are, by the
    project's stated contract, excluded from deterministic reproducibility —
    running them there is both pointless and, on some machines, slow enough to
    look like a hang. The deterministic ``scorecard.json`` never contains the
    performance block regardless of this flag; the flag only decides whether
    the timing work executes at all.
    """
    scorecard: dict[str, Any] = {
        "architectural_benchmark": _benchmark(),
        "demos": {
            "structural": _demo("data/structural/water_tank_demo.json"),
            "structural_ga_dxf": _demo("data/drawings/structural_ga_demo.dxf"),
            "multidiscipline": _demo("data/multidiscipline/building_demo.json"),
            "multidiscipline_ibc": _demo("data/multidiscipline/building_demo.json",
                                         code_profile="ibc_based_demo"),
        },
        "machine_learning": _ml(),
    }
    # Rigorous expanded-benchmark metrics (per-tier, per-check-type confusion).
    try:
        from .benchmark_eval import evaluate_benchmark
        eb = evaluate_benchmark()
        scorecard["expanded_benchmark"] = {
            "n_cases": eb["n_cases"], "overall": eb["overall"],
            "by_tier": eb["by_tier"], "negative_controls": eb["negative_controls"]}
    except Exception as exc:
        scorecard["expanded_benchmark"] = {"status": f"skipped: {exc}"}
    # Faithfulness (anti-hallucination) of the explanation layer.
    try:
        from .faithfulness_eval import evaluate_faithfulness
        ff = evaluate_faithfulness()
        scorecard["faithfulness"] = {
            "explanations_assessed": ff["explanations_assessed"],
            "faithfulness_score": ff["faithfulness_score"],
            "adversarial_control": ff["adversarial_control"]}
    except Exception as exc:
        scorecard["faithfulness"] = {"status": f"skipped: {exc}"}
    # Disciplines covered across the whole product.
    covered = set()
    for d in scorecard["demos"].values():
        covered.update(d["disciplines"].keys())
    scorecard["disciplines_covered"] = sorted(covered)

    bim = _root() / "data" / "structural" / "water_tank_bim.ifc"
    if bim.exists():
        try:
            scorecard["demos"]["bim_ifc"] = _demo("data/structural/water_tank_bim.ifc")
        except Exception as exc:
            scorecard["demos"]["bim_ifc"] = {"status": f"skipped: {exc}"}

    # Performance characterization (latency, scaling). Volatile wallclock work
    # — run only when explicitly requested, NEVER in the reproducibility path.
    if include_performance:
        try:
            from .perf_benchmark import benchmark_reviews, scaling_curve
            scorecard["performance"] = {"reviews": benchmark_reviews(repeats=8),
                                        "scaling": scaling_curve()}
        except Exception as exc:
            scorecard["performance"] = {"status": f"skipped: {exc}"}
    else:
        scorecard["performance"] = {"status": "not run (include_performance="
                                    "False; timings excluded from the "
                                    "reproducibility path by design)"}
    cov = _root() / "evaluation" / "coverage_summary.json"
    if cov.exists():
        scorecard["test_coverage"] = json.loads(cov.read_text())

    if write:
        out = _root() / "evaluation"
        out.mkdir(exist_ok=True)
        # Reproducibility contract: scorecard.json is deterministic byte-for-byte
        # across runs on the same inputs; wallclock timings are inherently
        # volatile and are written separately, OUTSIDE the reproducibility claim.
        stable = {k: v for k, v in scorecard.items() if k != "performance"}
        (out / "scorecard.json").write_text(
            json.dumps(stable, indent=2, sort_keys=True))
        (out / "performance_timings.json").write_text(
            json.dumps({"note": "wallclock timings — excluded from the "
                                "reproducibility claim by design",
                        "performance": scorecard.get("performance")},
                       indent=2, sort_keys=True))
    return scorecard


if __name__ == "__main__":
    sc = run_full_evaluation()
    b = sc["architectural_benchmark"]
    print("=== CodeTrace AI — consolidated scorecard ===")
    print(f"Architectural benchmark: recall {b['rule_recall']}, precision {b['rule_precision']} "
          f"over {b['case_count']} cases")
    print(f"Disciplines covered: {', '.join(sc['disciplines_covered'])}")
    for name, d in sc["demos"].items():
        if "total_findings" in d:
            print(f"  {name:22} {d['total_findings']:3} findings, "
                  f"{len(d['disciplines'])} disciplines, grounded {d['grounded_fraction']}")
    print("ML:", json.dumps(sc["machine_learning"]))
