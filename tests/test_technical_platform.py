import asyncio
import unittest
from pathlib import Path

from src.traceable_copilot.async_orchestrator import async_map, build_async_orchestration_plan
from src.traceable_copilot.golden_snapshots import build_golden_snapshot_manifest, diff_snapshot_manifests
from src.traceable_copilot.loader import load_json
from src.traceable_copilot.review_cache import build_review_cache_index, stable_hash
from src.traceable_copilot.rule_conflicts import analyze_rule_conflicts
from src.traceable_copilot.schema_contract import audit_result_contract, build_openapi_contract
from src.traceable_copilot.trace_query import TraceQueryError, parse_trace_query, query_findings
from src.traceable_copilot.platform_metrics_pipeline import build_v11_scorecard
from src.traceable_copilot.cli import review_case

ROOT = Path(__file__).resolve().parents[1]


class TestTechnicalPlatform(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_json(ROOT / "data/rules.json")
        cls.clauses = load_json(ROOT / "data/clause_bank.json")
        cls.occupancy = ROOT / "data/occupancy_profiles.json"
        cls.results = {
            "case_10_mixed_use_high_risk.json": review_case(
                str(ROOT / "data/cases/case_10_mixed_use_high_risk.json"),
                str(ROOT / "data/rules.json"),
                str(ROOT / "data/clause_bank.json"),
                None,
                str(cls.occupancy),
            )
        }

    def test_openapi_contract_contains_review_endpoint(self):
        contract = build_openapi_contract()
        self.assertEqual(contract["openapi"], "3.1.0")
        self.assertIn("/v1/reviews", contract["paths"])
        self.assertIn("Finding", contract["components"]["schemas"])

    def test_result_contract_audit_passes_case10(self):
        audit = audit_result_contract(self.results)
        self.assertGreaterEqual(audit["finding_contract_pass_rate"], 0.98)
        self.assertEqual(audit["status"], "contract_stable")

    def test_async_map_and_orchestration_plan(self):
        async def double(x):
            await asyncio.sleep(0)
            return x * 2
        out = asyncio.run(async_map([1, 2, 3], double, concurrency=2))
        self.assertEqual(out, [2, 4, 6])
        plan = build_async_orchestration_plan(self.results, target_concurrency=2)
        self.assertGreaterEqual(plan["span_count"], 4)
        self.assertGreaterEqual(plan["estimated_speedup"], 1)

    def test_review_cache_index_is_content_addressed(self):
        index = build_review_cache_index(self.results)
        self.assertEqual(index["entry_count"], 1)
        self.assertEqual(index["reuse_eligibility_rate"], 1.0)
        self.assertEqual(len(index["entries"][0]["cache_key"]), 64)
        self.assertEqual(len(stable_hash({"a": 1})), 64)

    def test_golden_snapshot_manifest_is_stable(self):
        snap1 = build_golden_snapshot_manifest(self.results)
        snap2 = build_golden_snapshot_manifest(self.results)
        self.assertEqual(snap1["suite_hash"], snap2["suite_hash"])
        self.assertFalse(diff_snapshot_manifests(snap1, snap2)["suite_changed"])

    def test_trace_query_language(self):
        filters = parse_trace_query("severity=fail AND priority=P1")
        self.assertEqual(filters, [("severity", "fail"), ("priority", "P1")])
        result = query_findings(self.results, "priority=P1")
        self.assertGreaterEqual(result["match_count"], 1)
        with self.assertRaises(TraceQueryError):
            parse_trace_query("message contains unsafe")

    def test_rule_conflict_analyzer_passes_demo_rules(self):
        analysis = analyze_rule_conflicts(self.rules)
        self.assertEqual(analysis["duplicate_id_count"], 0)
        self.assertIn(analysis["static_analysis_status"], {"pass", "requires_rule_author_review"})

    def test_v11_scorecard_builder(self):
        score = build_v11_scorecard(
            benchmark={"rule_recall": 0.97, "rule_precision": 0.92},
            conformance={"portfolio_traceability_score": 99},
            guardrails={"average_grounding_score": 97},
            engineering_scorecard={"overall_score": 91},
            contract_audit={"finding_contract_pass_rate": 1.0},
            async_plan={"estimated_speedup": 2.1},
            cache_index={"reuse_eligibility_rate": 1.0},
            snapshots={"snapshot_count": 10},
            rule_conflicts={"static_analysis_status": "pass"},
            code_metrics={"v11_assessment": {"engineering_depth_score": 86}},
        )
        self.assertGreaterEqual(score["overall_score"], 85)
        self.assertIn("new_code_first_capabilities", score)


if __name__ == "__main__":
    unittest.main()
