import tempfile
import unittest
from pathlib import Path

from src.traceable_copilot.cli import review_case
from src.traceable_copilot.contract_harness import InMemoryReviewAPI, build_contract_test_report
from src.traceable_copilot.explainability_linter import build_explainability_lint_report
from src.traceable_copilot.guid_traceability import build_guid_traceability_audit, pseudo_ifc_guid
from src.traceable_copilot.invariant_fuzzer import run_invariant_fuzzer
from src.traceable_copilot.loader import load_json
from src.traceable_copilot.sdk_generator import build_sdk_manifest
from src.traceable_copilot.schema_contract import build_openapi_contract
from src.traceable_copilot.sqlite_store import SQLiteReviewStore, build_sqlite_persistence_audit
from src.traceable_copilot.hardening_pipeline import build_v12_scorecard

ROOT = Path(__file__).resolve().parents[1]


class TestCodeHardening(unittest.TestCase):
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

    def test_sqlite_store_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "store.sqlite"
            audit = build_sqlite_persistence_audit(self.results, db)
            self.assertEqual(audit["status"], "persistent_store_ready")
            store = SQLiteReviewStore(db)
            loaded = store.get_review(self.case_path.name)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["project"]["name"], self.result["project"]["name"])

    def test_contract_harness(self):
        api = InMemoryReviewAPI(self.results)
        response = api.create_review(self.case_path.name)
        self.assertEqual(response["status_code"], 201)
        report = build_contract_test_report(self.results)
        self.assertEqual(report["status"], "contract_tests_pass")
        self.assertGreaterEqual(report["pass_rate"], 1.0)

    def test_sdk_manifest_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = build_sdk_manifest(build_openapi_contract(), Path(tmp) / "client.py")
            self.assertEqual(manifest["generated_sdk"]["status"], "sdk_generated")
            self.assertGreaterEqual(manifest["coverage_ratio"], 0.3)

    def test_invariant_fuzzer_passes(self):
        report = run_invariant_fuzzer(self.design, self.rules, self.occupancy, seeds=8)
        self.assertEqual(report["status"], "invariants_hold")
        self.assertEqual(report["failure_count"], 0)

    def test_guid_roundtrip_audit(self):
        guid = pseudo_ifc_guid("p", "room", "R1")
        self.assertTrue(guid.startswith("IFC-"))
        audit = build_guid_traceability_audit(self.design, self.result)
        self.assertIn(audit["status"], {"bim_traceability_ready", "bim_traceability_partial"})
        self.assertGreaterEqual(audit["finding_roundtrip"]["roundtrip_coverage"], 0.7)

    def test_explainability_linter(self):
        report = build_explainability_lint_report(self.results)
        self.assertGreaterEqual(report["pass_rate"], 0.8)
        self.assertIn("status", report)

    def test_v12_scorecard(self):
        scorecard = build_v12_scorecard(
            benchmark={"rule_recall": 0.97, "rule_precision": 0.92},
            v11_scorecard={"overall_score": 95},
            persistence={"status": "persistent_store_ready"},
            contract_tests={"pass_rate": 1.0},
            sdk_manifest={"coverage_ratio": 1.0},
            fuzzer={"pass_rate": 1.0},
            guid={"finding_roundtrip": {"roundtrip_coverage": 0.9}},
            explainability={"pass_rate": 0.95},
        )
        self.assertGreaterEqual(scorecard["overall_score"], 90)
        self.assertIn("items_tackled_from_v11_frontier", scorecard)


if __name__ == "__main__":
    unittest.main()
