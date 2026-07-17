import unittest
from pathlib import Path

from src.traceable_copilot.loader import load_json
from src.traceable_copilot.deployment_constraints import build_deployment_constraints
from src.traceable_copilot.research_cost_model import build_research_cost_model
from src.traceable_copilot.pilot_analytics import build_pilot_pipeline
from src.traceable_copilot.bcf_exporter import findings_to_bcf_like
from src.traceable_copilot.system_of_record import build_event_ledger

ROOT = Path(__file__).resolve().parents[1]


class TestGovernanceAndRiskTwin(unittest.TestCase):
    def test_cost_model_has_36_month_projection(self):
        model = build_research_cost_model()
        self.assertEqual(len(model["monthly_projection"]), 36)
        self.assertGreater(model["summary"]["month_36_arr_run_rate_usd"], model["summary"]["month_12_arr_run_rate_usd"])
        self.assertIn("pricing_plans", model)

    def test_pilot_pipeline_has_weighted_arr(self):
        pipeline = build_pilot_pipeline()
        self.assertGreater(pipeline["weighted_pipeline_arr_usd"], 0)
        self.assertGreaterEqual(pipeline["account_count"], 4)

    def test_deployment_constraints_scores_controls(self):
        report = build_deployment_constraints(
            conformance={"portfolio_traceability_score": 99.0},
            guardrails={"average_grounding_score": 98.0},
            release_gate={"overall_status": "green"},
            integration_manifest={"integrations": [1, 2, 3, 4]},
            roi={"outputs": {"roi_multiple": 4.2}},
        )
        self.assertGreaterEqual(report["overall_score"], 80)
        self.assertTrue(report["controls"])

    def test_bcf_like_export_shape(self):
        findings = load_json(ROOT / "outputs/case_10_mixed_use_high_risk_report.json")["findings"]
        package = findings_to_bcf_like(findings, {"name": "Case 10"})
        self.assertEqual(package["topic_count"], len(findings))
        self.assertIn("topics", package)
        self.assertIn("guid", package["topics"][0])

    def test_event_ledger_captures_review_events(self):
        case = load_json(ROOT / "outputs/case_03_egress_risk_report.json")
        ledger = build_event_ledger({"case_03_egress_risk.json": case})
        self.assertGreater(ledger["event_count"], 1)
        self.assertIn("finding_opened", ledger["event_types"])


if __name__ == "__main__":
    unittest.main()
