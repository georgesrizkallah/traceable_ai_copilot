import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestAdvancedPlatform(unittest.TestCase):
    def test_v06_outputs_exist(self):
        expected = [
            "uncertainty_analysis.json",
            "grounded_ai_guardrail_audit.json",
            "rulepack_lifecycle_plan.json",
            "pilot_assurance_case.json",
            "adoption_readiness_score.json",
            "integration_manifest.json",
            "ontology_mapping_case_10.json",
            "adversarial_stress_suite.json",
        ]
        for name in expected:
            self.assertTrue((ROOT / "outputs" / name).exists(), name)

    def test_guardrail_audit_is_grounded(self):
        audit = json.loads((ROOT / "outputs" / "grounded_ai_guardrail_audit.json").read_text())
        self.assertGreaterEqual(audit["average_grounding_score"], 90)
        self.assertEqual(audit["blocked_ai_explanation_count"], 0)

    def test_rulepack_lifecycle_has_no_missing_demo_clauses(self):
        lifecycle = json.loads((ROOT / "outputs" / "rulepack_lifecycle_plan.json").read_text())
        self.assertEqual(lifecycle["missing_clause_rule_ids"], [])
        self.assertGreaterEqual(lifecycle["rule_count"], 19)

    def test_assurance_case_is_pilot_ready_with_controls(self):
        assurance = json.loads((ROOT / "outputs" / "pilot_assurance_case.json").read_text())
        self.assertIn("pilot_ready", assurance["overall_status"])
        self.assertGreaterEqual(assurance["supported_claim_count"], 3)

    def test_adoption_readiness_selects_pilot_segment(self):
        market = json.loads((ROOT / "outputs" / "adoption_readiness_score.json").read_text())
        self.assertEqual(market["recommended_beachhead"], "mid_size_architecture_engineering")


if __name__ == "__main__":
    unittest.main()
