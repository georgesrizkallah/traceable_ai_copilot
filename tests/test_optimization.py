import unittest

from src.traceable_copilot.conformance import score_traceability
from src.traceable_copilot.impact_estimation import build_roi_model
from src.traceable_copilot.review_feedback import summarize_feedback
from src.traceable_copilot.tickets import findings_to_tickets


class OptimizationLayerTests(unittest.TestCase):
    def test_impact_model_has_positive_value(self):
        model = build_roi_model({"monthly_platform_price_usd": 1000})
        self.assertGreater(model["outputs"]["monthly_hours_saved"], 0)
        self.assertGreater(model["outputs"]["gross_monthly_value_usd"], 0)

    def test_feedback_summary_counts_decisions(self):
        summary = summarize_feedback([
            {"decision": "confirmed", "rule_id": "R1", "reviewer_role": "architect"},
            {"decision": "false_positive", "rule_id": "R1", "reviewer_role": "architect"},
        ])
        self.assertEqual(summary["feedback_event_count"], 2)
        self.assertEqual(summary["decision_counts"]["confirmed"], 1)
        self.assertEqual(summary["decision_counts"]["false_positive"], 1)

    def test_ticket_export_shape(self):
        tickets = findings_to_tickets([
            {
                "priority": "P1", "rule_name": "Door width", "rule_id": "D1", "clause_reference": "C1",
                "element": {"type": "door", "id": "D-1"}, "risk_score": 90,
                "confidence": 0.9, "message": "Door too narrow", "evidence_hash": "abc",
                "remediation": {"owner_discipline": "Architecture", "recommended_next_step": "Widen door"},
            }
        ], {"name": "Demo"})
        self.assertEqual(len(tickets), 1)
        self.assertIn("[P1]", tickets[0]["title"])
        self.assertEqual(tickets[0]["owner_discipline"], "Architecture")

    def test_traceability_flags_missing_fields(self):
        result = {"review_manifest": {}, "findings": [{"rule_id": "R1"}]}
        scored = score_traceability(result)
        self.assertLess(scored["traceability_score"], 100)
        self.assertGreater(scored["gap_count"], 0)


if __name__ == "__main__":
    unittest.main()
