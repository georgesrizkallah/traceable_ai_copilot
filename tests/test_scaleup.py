from pathlib import Path
import unittest

from src.traceable_copilot.loader import load_json
from src.traceable_copilot.validation import validate_rulepack
from src.traceable_copilot.provenance import build_review_manifest
from src.traceable_copilot.remediation import enrich_with_remediation
from src.traceable_copilot.retrieval import ClauseRetriever
from src.traceable_copilot.rule_engine import run_checks
from src.traceable_copilot.sarif_exporter import findings_to_sarif_like

ROOT = Path(__file__).resolve().parents[1]


class ScaleupTests(unittest.TestCase):
    def test_rulepack_validates_without_errors(self):
        rules = load_json(ROOT / "data/rules.json")
        clauses = load_json(ROOT / "data/clause_bank.json")
        result = validate_rulepack(rules, clauses)
        self.assertTrue(result["passed"])
        self.assertEqual(result["error_count"], 0)

    def test_review_manifest_is_stable_shape(self):
        design = load_json(ROOT / "data/cases/case_02_small_room_and_door.json")
        rules = load_json(ROOT / "data/rules.json")
        clauses = load_json(ROOT / "data/clause_bank.json")
        findings = run_checks(design, rules, load_json(ROOT / "data/occupancy_profiles.json"))
        manifest = build_review_manifest(design=design, rules=rules, clauses=clauses, findings=findings)
        self.assertTrue(manifest["review_id"].startswith("CTR-"))
        self.assertIn("design_sha256", manifest["input_hashes"])

    def test_remediation_and_sarif_exports(self):
        design = load_json(ROOT / "data/cases/case_03_egress_risk.json")
        rules = load_json(ROOT / "data/rules.json")
        clauses = load_json(ROOT / "data/clause_bank.json")
        retriever = ClauseRetriever(clauses)
        findings = enrich_with_remediation([retriever.attach_clause(f) for f in run_checks(design, rules, load_json(ROOT / "data/occupancy_profiles.json"))])
        self.assertTrue(findings)
        self.assertIn("remediation", findings[0])
        sarif = findings_to_sarif_like(findings, design.get("project"))
        self.assertIn("runs", sarif)
        self.assertTrue(sarif["runs"][0]["results"])


if __name__ == "__main__":
    unittest.main()
