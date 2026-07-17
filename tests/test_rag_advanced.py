from pathlib import Path
import unittest

from src.traceable_copilot.agentic_bim_os import build_connector_manifest
from src.traceable_copilot.citation_contracts import build_span_citation_contract
from src.traceable_copilot.clause_rule_compiler import compile_rule_candidates
from src.traceable_copilot.evidence_lattice import build_evidence_lattice
from src.traceable_copilot.frontier_scorecard import build_frontier_scorecard
from src.traceable_copilot.loader import load_json
from src.traceable_copilot.future_work_context import build_frontier_matrix
from src.traceable_copilot.multi_corpus_rag import build_source_change_impact, diff_corpora, make_versioned_corpus, simulate_next_rulepack_version
from src.traceable_copilot.rag_corpus import build_rag_corpus
from src.traceable_copilot.rag_index import build_hybrid_index
from src.traceable_copilot.rag_pipeline import advanced_retrieve_for_findings
from src.traceable_copilot.retrieval import ClauseRetriever
from src.traceable_copilot.rule_engine import run_checks

ROOT = Path(__file__).resolve().parents[1]


class TestAdvancedRag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_json(ROOT / "data" / "rules.json")
        cls.clauses = load_json(ROOT / "data" / "clause_bank.json")
        cls.occupancy = load_json(ROOT / "data" / "occupancy_profiles.json")
        cls.chunks = build_rag_corpus(cls.rules, cls.clauses, max_tokens=70)
        cls.index = build_hybrid_index(cls.chunks)
        design = load_json(ROOT / "data" / "cases" / "case_10_mixed_use_high_risk.json")
        retriever = ClauseRetriever(cls.clauses)
        cls.findings = [retriever.attach_clause(f) for f in run_checks(design, cls.rules, occupancy_profile=cls.occupancy)]
        cls.results = {"case_10_mixed_use_high_risk.json": {"findings": cls.findings, "project": design.get("project", {})}}
        cls.advanced = advanced_retrieve_for_findings(cls.findings, cls.index, limit=20)

    def test_frontier_matrix_is_structured(self):
        m = build_frontier_matrix()
        self.assertGreaterEqual(m["frontier_capability_count"], 8)
        self.assertGreaterEqual(m["frontier_implementation_ratio"], 0.8)
        self.assertIn("positioning_caveat", m)

    def test_multi_corpus_diff_and_impact(self):
        old = make_versioned_corpus(self.chunks, corpus_id="demo", version="1", jurisdiction="global")
        new = simulate_next_rulepack_version(make_versioned_corpus(self.chunks, corpus_id="demo", version="2", jurisdiction="global"))
        d = diff_corpora(old, new)
        impact = build_source_change_impact(d, self.findings)
        self.assertGreaterEqual(d["changed_count"], 1)
        self.assertIn("impacted_finding_count", impact)

    def test_evidence_lattice_has_support(self):
        lattice = build_evidence_lattice(self.results, self.advanced)
        self.assertGreater(lattice["metrics"]["node_count"], 0)
        self.assertGreaterEqual(lattice["metrics"]["support_coverage"], 0.8)

    def test_compiler_generates_human_review_candidates(self):
        c = compile_rule_candidates(self.chunks)
        self.assertGreaterEqual(c["candidate_count"], 5)
        self.assertTrue(all(x["activation_status"] == "draft_requires_professional_review" for x in c["candidates"]))

    def test_span_contract_is_grounded(self):
        contract = build_span_citation_contract(self.advanced)
        self.assertGreater(contract["span_count"], 0)
        self.assertEqual(contract["contract_status"], "span_grounded")

    def test_connector_manifest_and_scorecard(self):
        frontier = build_frontier_matrix()
        lattice = build_evidence_lattice(self.results, self.advanced)
        compiler = compile_rule_candidates(self.chunks)
        old = make_versioned_corpus(self.chunks, corpus_id="demo", version="1", jurisdiction="global")
        new = simulate_next_rulepack_version(make_versioned_corpus(self.chunks, corpus_id="demo", version="2", jurisdiction="global"))
        impact = build_source_change_impact(diff_corpora(old, new), self.findings)
        span = build_span_citation_contract(self.advanced)
        connectors = build_connector_manifest()
        score = build_frontier_scorecard(frontier_matrix=frontier, lattice=lattice, compiler=compiler, span_contract=span, source_impact=impact, connector_manifest=connectors, v15_scorecard={"rag_platform_score": 100})
        self.assertGreaterEqual(len(connectors["tool_contracts"]), 5)
        self.assertGreaterEqual(score["frontier_score"], 80)


if __name__ == "__main__":
    unittest.main()
