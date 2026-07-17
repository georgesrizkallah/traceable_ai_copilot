import tempfile
import unittest
from pathlib import Path

from src.traceable_copilot.boundary_analysis import analyze_threshold_boundaries
from src.traceable_copilot.bcf_zip import write_bcf_like_zip
from src.traceable_copilot.cli import review_case
from src.traceable_copilot.loader import load_json
from src.traceable_copilot.multi_objective_optimizer import optimize_design_options
from src.traceable_copilot.release_reproducibility import build_release_reproducibility_manifest
from src.traceable_copilot.rule_coverage import build_rule_coverage_matrix
from src.traceable_copilot.delivery_scorecard import build_v13_semester_scorecard
from src.traceable_copilot.project_scope_register import build_semester_workload_plan
from src.traceable_copilot.spatial_kernel import analyze_spatial_kernel, synthesize_rectangles

ROOT = Path(__file__).resolve().parents[1]


class TestComprehensiveScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case_path = ROOT / "data/cases/case_10_mixed_use_high_risk.json"
        cls.rules = load_json(ROOT / "data/rules.json")
        cls.occupancy = load_json(ROOT / "data/occupancy_profiles.json")
        cls.design = load_json(cls.case_path)
        cls.result = review_case(
            str(cls.case_path),
            str(ROOT / "data/rules.json"),
            str(ROOT / "data/clause_bank.json"),
            None,
            str(ROOT / "data/occupancy_profiles.json"),
        )
        cls.results = {cls.case_path.name: cls.result}

    def test_semester_workload_is_full_scale(self):
        plan = build_semester_workload_plan()
        self.assertGreaterEqual(plan["planned_hours"], 240)
        self.assertGreaterEqual(plan["deliverable_count"], 20)
        self.assertGreaterEqual(len(plan["work_packages"]), 10)

    def test_spatial_kernel_synthesizes_rooms(self):
        rects = synthesize_rectangles(self.design)
        self.assertEqual(len(rects), len(self.design["rooms"]))
        analysis = analyze_spatial_kernel(self.design)
        self.assertGreater(analysis["net_room_area_m2"], 0)
        self.assertIn("synthesized_geometry_used", analysis["quality_flags"])

    def test_rule_coverage_matrix(self):
        coverage = build_rule_coverage_matrix(self.results, self.rules)
        self.assertGreater(coverage["rule_count"], 10)
        self.assertGreater(coverage["coverage_ratio"], 0)
        self.assertIn("matrix", coverage)

    def test_boundary_analysis(self):
        boundary = analyze_threshold_boundaries(self.results)
        self.assertGreater(boundary["finding_count_analyzed"], 0)
        self.assertIn("band_counts", boundary)

    def test_multi_objective_optimizer(self):
        optimizer = optimize_design_options(self.design, self.rules, self.occupancy, max_options=5)
        self.assertGreater(optimizer["candidate_patch_count"], 0)
        self.assertIsNotNone(optimizer["recommended_option"])

    def test_bcf_zip_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = write_bcf_like_zip(self.result, Path(tmp) / "topics.zip")
            self.assertEqual(manifest["status"], "bcf_like_zip_exported")
            self.assertGreater(manifest["topic_count"], 0)

    def test_reproducibility_manifest(self):
        manifest = build_release_reproducibility_manifest(ROOT, max_files=50)
        self.assertGreaterEqual(manifest["file_count"], 40)
        self.assertIn("aggregate_manifest_sha256", manifest)

    def test_v13_scorecard(self):
        scorecard = build_v13_semester_scorecard(
            v12={"overall_score": 94.5},
            workload=build_semester_workload_plan(),
            coverage={"coverage_ratio": 0.8},
            boundary={"finding_count_analyzed": 10},
            optimizer={"recommended_option": {"id": "x"}},
            spatial={"room_count": 3},
            reproducibility={"file_count": 100},
        )
        self.assertGreaterEqual(scorecard["overall_score"], 90)
        self.assertEqual(scorecard["status"], "full_semester_scale_ready")


if __name__ == "__main__":
    unittest.main()
