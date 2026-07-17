import unittest
from pathlib import Path

from src.traceable_copilot.loader import load_json
from src.traceable_copilot.enterprise_api import build_enterprise_api_contract
from src.traceable_copilot.evidence_pack import build_evidence_pack
from src.traceable_copilot.model_risk_management import build_model_risk_management
from src.traceable_copilot.design_option_optimizer import build_design_option_optimizer
from src.traceable_copilot.research_resource_plan import build_research_resource_plan

ROOT = Path(__file__).resolve().parents[1]


class TestInteropAndValidation(unittest.TestCase):
    def test_enterprise_api_contract_has_webhooks_and_scopes(self):
        contract = build_enterprise_api_contract()
        self.assertGreaterEqual(contract["endpoint_count"], 8)
        self.assertGreaterEqual(contract["webhook_count"], 5)
        self.assertIn("review:read", contract["permission_scopes"])

    def test_evidence_pack_can_be_pilot_ready(self):
        pack = build_evidence_pack(
            benchmark={"rule_recall": 0.95, "rule_precision": 0.9},
            conformance={"portfolio_traceability_score": 99.0},
            guardrails={"average_grounding_score": 98.0},
            procurement={"overall_score": 83.0},
            monitor={"checks": [{"passed": True}, {"passed": True}, {"passed": True}]},
            assurance_case={"case_version": "test"},
        )
        self.assertEqual(pack["decision"], "ready_for_controlled_design_partner_pilot")
        self.assertEqual(len(pack["claims"]), 4)

    def test_model_risk_management_has_register(self):
        mrm = build_model_risk_management(
            guardrails={"average_grounding_score": 98.0},
            uncertainty={"borderline_finding_count": 2},
            adversarial={"scenario_count": 4},
        )
        self.assertGreaterEqual(mrm["risk_count"], 5)
        self.assertGreater(mrm["readiness_score"], 80)

    def test_design_option_optimizer_ranks_scenarios(self):
        twin = load_json(ROOT / "outputs/scenario_risk_twin.json")
        opt = build_design_option_optimizer(scenario_twin=twin)
        self.assertGreaterEqual(opt["evaluated_option_count"], 1)
        self.assertIn("recommended_option", opt)

    def test_resource_plan_balances_budget(self):
        plan = build_research_resource_plan(
            research_cost_model={"summary": {"month_36_arr_run_rate_usd": 100000}},
            pilot_pipeline={"weighted_pipeline_arr_usd": 50000},
        )
        self.assertEqual(plan["recommended_preseed_or_grant_target_usd"], plan["allocation_total_usd"])
        self.assertGreaterEqual(len(plan["milestones"]), 5)


if __name__ == "__main__":
    unittest.main()
