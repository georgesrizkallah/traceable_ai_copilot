"""v0.13 full-semester technical program output generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .bcf_zip import write_bcf_like_zip
from .boundary_analysis import analyze_threshold_boundaries
from .loader import load_json, save_json
from .multi_objective_optimizer import optimize_design_options
from .release_reproducibility import build_release_reproducibility_manifest
from .rule_coverage import build_rule_coverage_matrix
from .delivery_scorecard import build_v13_semester_scorecard
from .project_scope_register import build_semester_workload_plan
from .spatial_kernel import analyze_spatial_kernel


def write_v13_outputs(*, root: Path, cases_dir: Path, results: dict[str, Any], rules: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None, out: Path, v12_scorecard: dict[str, Any]) -> dict[str, Any]:
    workload = build_semester_workload_plan()
    save_json(workload, out / "semester_workload_plan_v13.json")

    coverage = build_rule_coverage_matrix(results, rules)
    save_json(coverage, out / "rule_test_coverage_matrix_v13.json")

    boundary = analyze_threshold_boundaries(results)
    save_json(boundary, out / "threshold_boundary_analysis_v13.json")

    base_case_path = cases_dir / "case_10_mixed_use_high_risk.json"
    if base_case_path.exists():
        design = load_json(base_case_path)
        optimizer = optimize_design_options(design, rules, occupancy_profile=occupancy_profile)
        spatial = analyze_spatial_kernel(design)
        bcf = write_bcf_like_zip(results.get(base_case_path.name, {}), out / "case_10_v13_bcf_like_topics.zip")
    else:
        optimizer = {"status": "case_missing"}
        spatial = {"status": "case_missing"}
        bcf = {"status": "case_missing"}
    save_json(optimizer, out / "multi_objective_design_optimizer_v13.json")
    save_json(spatial, out / "spatial_kernel_analysis_case_10_v13.json")
    save_json(bcf, out / "bcf_like_zip_export_manifest_v13.json")

    reproducibility = build_release_reproducibility_manifest(root)
    save_json(reproducibility, out / "release_reproducibility_manifest_v13.json")

    scorecard = build_v13_semester_scorecard(v12=v12_scorecard, workload=workload, coverage=coverage, boundary=boundary, optimizer=optimizer, spatial=spatial, reproducibility=reproducibility)
    save_json(scorecard, out / "v13_full_semester_scorecard.json")

    return {"workload": workload, "coverage": coverage, "boundary": boundary, "optimizer": optimizer, "spatial": spatial, "bcf_zip": bcf, "reproducibility": reproducibility, "scorecard": scorecard}
