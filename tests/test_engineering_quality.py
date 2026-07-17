import unittest
from pathlib import Path

from src.traceable_copilot.domain import bind_design_model, model_quality_report
from src.traceable_copilot.egress_network import diagnose_egress_network
from src.traceable_copilot.incremental_review import build_incremental_review_plan
from src.traceable_copilot.loader import load_json
from src.traceable_copilot.mutation_testing import run_mutation_suite
from src.traceable_copilot.performance_profiler import benchmark_callable
from src.traceable_copilot.plugin_system import build_default_registry, build_execution_dag
from src.traceable_copilot.policy_vm import PolicyExpressionError, compile_policy, evaluate_expression, static_analyze_policies
from src.traceable_copilot.rule_engine import run_checks

ROOT = Path(__file__).resolve().parents[1]


class TestEngineeringQuality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case10 = load_json(ROOT / "data/cases/case_10_mixed_use_high_risk.json")
        cls.case10_rev = load_json(ROOT / "data/cases_revised/case_10_mixed_use_high_risk_revision_a.json")
        cls.rules = load_json(ROOT / "data/rules.json")
        cls.clauses = load_json(ROOT / "data/clause_bank.json")
        cls.occupancy = load_json(ROOT / "data/occupancy_profiles.json")

    def test_typed_domain_model_binds_case10(self):
        model = bind_design_model(self.case10)
        self.assertEqual(model.project.name, "Case 10 - Mixed Use High Risk")
        self.assertEqual(len(model.rooms), 3)
        self.assertIn("LAB1", model.room_index)
        quality = model_quality_report(model)
        self.assertGreaterEqual(quality["quality_score"], 90)

    def test_safe_policy_vm_evaluates_allowed_expression(self):
        compiled = compile_policy("area_m2 >= required_area_m2 and use in allowed_uses")
        self.assertIn("area_m2", compiled.required_names)
        result = compiled.evaluate({"area_m2": 10, "required_area_m2": 9, "use": "office", "allowed_uses": ["office"]})
        self.assertTrue(result)

    def test_safe_policy_vm_rejects_unsafe_call(self):
        with self.assertRaises(PolicyExpressionError):
            evaluate_expression("__import__('os').system('echo bad')", {})

    def test_static_policy_analysis_counts_rejections(self):
        analysis = static_analyze_policies([
            {"policy_id": "ok", "expression": "width_m >= 0.9"},
            {"policy_id": "bad", "expression": "open('x')"},
        ])
        self.assertEqual(analysis["compiled_count"], 1)
        self.assertEqual(analysis["rejected_count"], 1)

    def test_plugin_registry_and_execution_dag(self):
        registry = build_default_registry()
        manifest = registry.manifest()
        self.assertGreaterEqual(manifest["plugin_count"], 4)
        dag = build_execution_dag(registry)
        self.assertEqual(dag["stage_count"], 5)
        self.assertIn("core.egress_graph_checks", dag["registered_plugins"])

    def test_egress_network_diagnostics(self):
        diagnostics = diagnose_egress_network(self.case10)
        self.assertGreaterEqual(diagnostics["node_count"], 7)
        self.assertIn("LAB1", diagnostics["room_exit_paths"])
        self.assertGreaterEqual(diagnostics["worst_shortest_exit_distance_m"], 20)

    def test_incremental_review_plan_detects_changed_elements(self):
        plan = build_incremental_review_plan(self.case10, self.case10_rev)
        self.assertGreater(len(plan["changed_elements"]), 0)
        self.assertIn(plan["recommendation"], {"run_targeted_review", "run_full_review"})
        self.assertGreater(plan["cache_reuse_ratio"], 0)

    def test_mutation_suite_runs_deterministically(self):
        suite = run_mutation_suite(self.case10, self.rules, self.clauses, occupancy_profile=self.occupancy, seeds=3)
        self.assertEqual(suite["mutation_count"], 3)
        self.assertIn("interpretation", suite)

    def test_performance_profiler_runs_rule_engine(self):
        profile = benchmark_callable(lambda: run_checks(self.case10, self.rules, occupancy_profile=self.occupancy), iterations=3)
        self.assertEqual(profile["iterations"], 3)
        self.assertGreaterEqual(profile["p95_ms"], 0)


if __name__ == "__main__":
    unittest.main()
