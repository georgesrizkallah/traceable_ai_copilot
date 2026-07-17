from pathlib import Path
import json
import unittest

from src.traceable_copilot.loader import load_json
from src.traceable_copilot.rag_answer_engine import ConservativeRagAnswerEngine
from src.traceable_copilot.rag_corpus import build_rag_corpus
from src.traceable_copilot.rag_eval import evaluate_question_set, evaluate_retrieval_for_findings
from src.traceable_copilot.rag_grounding import GroundedFindingExplainer, build_grounded_rag_report
from src.traceable_copilot.rag_index import build_hybrid_index
from src.traceable_copilot.rule_engine import run_checks
from src.traceable_copilot.retrieval import ClauseRetriever

ROOT = Path(__file__).resolve().parents[1]


class TestRagGrounding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_json(ROOT / "data" / "rules.json")
        cls.clauses = load_json(ROOT / "data" / "clause_bank.json")
        cls.chunks = build_rag_corpus(cls.rules, cls.clauses)
        cls.index = build_hybrid_index(cls.chunks)
        cls.design = load_json(ROOT / "data" / "cases" / "case_10_mixed_use_high_risk.json")
        retriever = ClauseRetriever(cls.clauses)
        cls.findings = [retriever.attach_clause(f) for f in run_checks(cls.design, cls.rules, load_json(ROOT / "data" / "occupancy_profiles.json"))]

    def test_corpus_has_traceable_chunks(self):
        self.assertGreaterEqual(len(self.chunks), len(self.rules) * 2)
        sample = self.chunks[0]
        self.assertIn("chunk_id", sample)
        self.assertIn("source_type", sample)
        self.assertIn("token_count", sample)
        self.assertTrue(any(c.get("source_type") == "trace_bridge" for c in self.chunks))

    def test_hybrid_retrieval_finds_egress_clause(self):
        hits = self.index.search("EG-R003 graph computed egress travel distance DEMO-EGRESS 4.3", top_k=3)
        self.assertTrue(hits)
        top = hits[0]["chunk"]
        self.assertTrue(top.get("rule_id") == "EG-R003" or top.get("clause_reference") == "DEMO-EGRESS 4.3")

    def test_grounded_finding_explanation_has_citations(self):
        explainer = GroundedFindingExplainer(self.index, top_k=4)
        answer = explainer.explain(self.findings[0])
        self.assertGreaterEqual(answer["groundedness_score"], 0.75)
        self.assertGreaterEqual(len(answer["citations"]), 1)
        self.assertIn("answer_hash", answer["rag_trace"])

    def test_rag_answer_engine_is_conservative(self):
        answer = ConservativeRagAnswerEngine(self.index).answer("Which rule checks minimum egress door width?")
        self.assertIn("citations", answer)
        self.assertGreaterEqual(len(answer["citations"]), 1)
        self.assertIn("prototype evidence", answer["answer"].lower())

    def test_retrieval_evaluation_scores(self):
        results = {"case_10_mixed_use_high_risk.json": {"findings": self.findings}}
        eval_report = evaluate_retrieval_for_findings(results, self.index, top_k=5)
        self.assertGreaterEqual(eval_report["recall_at_k"], 0.8)
        self.assertGreater(eval_report["mrr"], 0)

    def test_question_set_evaluation_scores(self):
        question_set = load_json(ROOT / "data" / "rag_question_set.json")
        eval_report = evaluate_question_set(question_set, self.index, top_k=5)
        self.assertGreaterEqual(eval_report["pass_rate"], 0.75)

    def test_grounded_report_has_no_negative_counts(self):
        report = build_grounded_rag_report(self.findings, self.index, limit=3)
        self.assertEqual(report["finding_count_explained"], 3)
        self.assertGreaterEqual(report["citation_count"], 3)
        self.assertGreaterEqual(report["avg_groundedness_score"], 0.5)


if __name__ == "__main__":
    unittest.main()
