from __future__ import annotations

from pathlib import Path
import unittest

from src.traceable_copilot.loader import load_json
from src.traceable_copilot.rule_engine import run_checks, summarize_findings
from src.traceable_copilot.assumptions import infer_assumptions
from src.traceable_copilot.egress_graph import build_egress_graph, shortest_path

ROOT = Path(__file__).resolve().parents[1]
RULES = load_json(ROOT / "data" / "rules.json")
OCCUPANCY = load_json(ROOT / "data" / "occupancy_profiles.json")


class RuleEngineTests(unittest.TestCase):
    def check_types_for(self, case_name: str) -> set[str]:
        design = load_json(ROOT / "data" / "cases" / case_name)
        findings = run_checks(design, RULES, occupancy_profile=OCCUPANCY)
        return {f["check_type"] for f in findings}

    def test_compliant_case_has_no_findings(self):
        design = load_json(ROOT / "data" / "cases" / "case_01_compliant_small_office.json")
        findings = run_checks(design, RULES, occupancy_profile=OCCUPANCY)
        self.assertEqual(len(findings), 0)

    def test_small_room_case_flags_dimension_and_accessibility(self):
        check_types = self.check_types_for("case_02_small_room_and_door.json")
        self.assertIn("min_room_area", check_types)
        self.assertIn("min_room_width", check_types)
        self.assertIn("min_door_width", check_types)
        self.assertIn("accessible_door_width", check_types)

    def test_egress_case_flags_computed_travel_occupancy_capacity_and_corridor(self):
        design = load_json(ROOT / "data" / "cases" / "case_03_egress_risk.json")
        findings = run_checks(design, RULES, occupancy_profile=OCCUPANCY)
        check_types = {f["check_type"] for f in findings}
        self.assertIn("max_travel_distance", check_types)
        self.assertIn("max_computed_travel_distance", check_types)
        self.assertIn("min_exit_count_by_occupancy", check_types)
        self.assertIn("min_egress_capacity", check_types)
        self.assertIn("min_corridor_width", check_types)
        summary = summarize_findings(findings)
        self.assertGreaterEqual(summary.get("fail", 0), 3)
        self.assertGreater(summary.get("max_risk_score", 0), 70)

    def test_connectivity_case_flags_missing_room_door_and_door_connection(self):
        check_types = self.check_types_for("case_05_connectivity_risk.json")
        self.assertIn("room_has_door", check_types)
        self.assertIn("door_connectivity", check_types)
        self.assertIn("max_computed_travel_distance", check_types)

    def test_graph_shortest_path(self):
        design = load_json(ROOT / "data" / "cases" / "case_01_compliant_small_office.json")
        graph = build_egress_graph(design)
        path = shortest_path(graph, "R101", {"EXIT-A"})
        self.assertIsNotNone(path)
        self.assertLessEqual(path["distance_m"], 30)

    def test_assumptions_surface_missing_context(self):
        design = load_json(ROOT / "data" / "cases" / "case_06_data_quality_gaps.json")
        assumptions = infer_assumptions(design)
        ids = {a["assumption_id"] for a in assumptions}
        self.assertIn("A-001", ids)
        self.assertIn("A-002", ids)


class TestPlatformOutputs(unittest.TestCase):
    def test_rulepack_compiler_outputs_preview(self):
        from src.traceable_copilot.rulepack_compiler import compile_rulepack_dsl
        dsl = load_json(ROOT / "data" / "rulepack_dsl.json")
        report = compile_rulepack_dsl(dsl, existing_rules=RULES)
        self.assertGreaterEqual(report["compiled_rule_count"], 2)
        self.assertIn("coverage_by_check_type", report)

    def test_sensitivity_analysis_has_scenarios(self):
        from src.traceable_copilot.sensitivity import analyze_sensitivity
        clauses = load_json(ROOT / "data" / "clause_bank.json")
        design = load_json(ROOT / "data" / "cases" / "case_10_mixed_use_high_risk.json")
        report = analyze_sensitivity(design, RULES, clauses, OCCUPANCY)
        self.assertGreaterEqual(report["scenario_count"], 5)
        self.assertIn("volatility_index", report)

    def test_knowledge_graph_links_findings_to_rules(self):
        from src.traceable_copilot.knowledge_graph import build_compliance_knowledge_graph
        clauses = load_json(ROOT / "data" / "clause_bank.json")
        design = load_json(ROOT / "data" / "cases" / "case_03_egress_risk.json")
        findings = run_checks(design, RULES, occupancy_profile=OCCUPANCY)
        results = {"case_03_egress_risk.json": {"project": design.get("project", {}), "summary": summarize_findings(findings), "findings": findings}}
        graph = build_compliance_knowledge_graph(results, clauses)
        self.assertGreater(graph["node_count"], 0)
        self.assertIn("EVALUATED_BY", graph["relationships"])


if __name__ == "__main__":
    unittest.main()
