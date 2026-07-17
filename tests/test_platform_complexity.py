import unittest
from pathlib import Path

import pytest

from src.traceable_copilot.loader import load_json
from src.traceable_copilot.policy_dsl import build_policy_coverage_matrix
from src.traceable_copilot.release_gates import build_release_gate_scorecard
from src.traceable_copilot.scenario import simulate_scenarios
from src.traceable_copilot.waiver import analyze_waiver_register
from src.traceable_copilot.cli import batch_review

ROOT = Path(__file__).resolve().parents[1]


class ComplexityTests(unittest.TestCase):
    def test_policy_coverage_matrix_has_normalized_policies(self):
        rules = load_json(ROOT / "data/rules.json")
        matrix = build_policy_coverage_matrix(rules)
        self.assertGreater(matrix["policy_count"], 10)
        self.assertEqual(matrix["clause_reference_coverage_percent"], 100.0)
        self.assertTrue(matrix["normalized_policies"])

    def test_scenario_risk_twin_reduces_risk(self):
        design = load_json(ROOT / "data/cases/case_10_mixed_use_high_risk.json")
        rules = load_json(ROOT / "data/rules.json")
        clauses = load_json(ROOT / "data/clause_bank.json")
        scenarios = load_json(ROOT / "data/scenario_plan.json")
        occupancy = load_json(ROOT / "data/occupancy_profiles.json")
        twin = simulate_scenarios(design=design, rules=rules, clauses=clauses, scenarios=scenarios, occupancy_profile=occupancy)
        self.assertEqual(twin["scenario_count"], 3)
        self.assertGreaterEqual(twin["recommended_scenario"]["risk_reduction"], 0)

    @pytest.mark.slow
    def test_waiver_register_maps_to_findings(self):
        results = batch_review(
            str(ROOT / "data/cases"),
            str(ROOT / "data/rules.json"),
            str(ROOT / "data/clause_bank.json"),
            str(ROOT / "outputs/test_v05"),
            str(ROOT / "data/occupancy_profiles.json"),
            str(ROOT / "data/benchmark_expected.json"),
        )
        analysis = analyze_waiver_register(results, load_json(ROOT / "data/waiver_register.json"), today="2026-06-16")
        self.assertEqual(analysis["waiver_count"], 3)
        self.assertIn("accepted_risk_score", analysis)

    def test_release_gate_scorecard_shape(self):
        gate = build_release_gate_scorecard(
            rulepack_validation={"passed": True, "error_count": 0},
            benchmark={"rule_recall": 0.95, "rule_precision": 0.90},
            conformance={"portfolio_traceability_score": 99.0},
            portfolio={"portfolio_summary": {"by_priority": {"P1": 3}}},
        )
        self.assertIn(gate["overall_status"], {"green", "amber", "red"})
        self.assertEqual(gate["failed_count"], 0)


if __name__ == "__main__":
    unittest.main()
