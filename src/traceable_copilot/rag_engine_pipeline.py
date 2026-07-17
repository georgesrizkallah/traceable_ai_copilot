"""v0.14 RAG-max optimization pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .loader import load_json, save_json
from .rag_answer_engine import answer_question_set, ConservativeRagAnswerEngine
from .rag_corpus import build_rag_corpus, stable_hash
from .rag_eval import analyze_rag_corpus, build_rag_scorecard, evaluate_question_set, evaluate_retrieval_for_findings, evaluate_grounding_for_case
from .rag_index import build_hybrid_index


def _default_question_set(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {r.get("rule_id"): r for r in rules}
    def q(qid: str, question: str, rule_id: str) -> dict[str, Any]:
        r = by_id[rule_id]
        return {
            "question_id": qid,
            "question": question,
            "expected_rule_ids": [rule_id],
            "expected_clause_references": [r.get("clause_reference")],
        }
    return [
        q("Q-001", "Which rule supports graph-computed egress travel distance findings?", "EG-R003"),
        q("Q-002", "What evidence is needed when a room has no door or inaccessible layout?", "LAY-R001"),
        q("Q-003", "Which rule checks minimum egress door width?", "EG-R001"),
        q("Q-004", "How does the prototype treat missing project metadata?", "DATA-R001"),
        q("Q-005", "Which rule checks exit count based on occupant load?", "EG-R004"),
        q("Q-006", "What rule covers missing fire rating metadata?", "FIRE-R001"),
        q("Q-007", "How are accessible door widths evaluated?", "ACC-R001"),
        q("Q-008", "Which clause explains site setback risks?", "SITE-R001"),
    ]


def write_v14_outputs(*, root: Path, results: dict[str, Any], rules: list[dict[str, Any]], clauses: list[dict[str, Any]], out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    chunks = build_rag_corpus(rules, clauses, max_tokens=90)
    index = build_hybrid_index(chunks)
    save_json(chunks, out / "rag_corpus_chunks_v14.json")
    save_json(index.manifest, out / "rag_index_manifest_v14.json")
    corpus_analysis = analyze_rag_corpus(chunks)
    save_json(corpus_analysis, out / "rag_corpus_analysis_v14.json")

    question_path = root / "data" / "rag_question_set.json"
    question_set = load_json(question_path) if question_path.exists() else _default_question_set(rules)
    save_json(question_set, root / "data" / "rag_question_set.json")

    retrieval_eval = evaluate_retrieval_for_findings(results, index, top_k=5)
    save_json(retrieval_eval, out / "rag_retrieval_eval_v14.json")

    question_eval = evaluate_question_set(question_set, index, top_k=5)
    save_json(question_eval, out / "rag_question_eval_v14.json")

    case10 = results.get("case_10_mixed_use_high_risk.json") or next((v for k, v in results.items() if "case_10" in k), None) or {}
    grounded_report = evaluate_grounding_for_case(case10.get("findings", []), index, limit=10)
    save_json(grounded_report, out / "case_10_rag_grounded_report_v14.json")

    answer_set = answer_question_set(question_set, index)
    save_json(answer_set, out / "rag_answer_set_v14.json")

    engine = ConservativeRagAnswerEngine(index, top_k=5)
    demo_answer = engine.answer("Why was LAB1 flagged for egress travel distance and what evidence supports it?")
    save_json(demo_answer, out / "rag_demo_answer_lab1_v14.json")

    scorecard = build_rag_scorecard(
        retrieval_eval=retrieval_eval,
        question_eval=question_eval,
        grounded_report=grounded_report,
        index_manifest=index.manifest,
    )
    scorecard["v14_release_hash"] = stable_hash({
        "index": index.manifest,
        "retrieval_eval": retrieval_eval,
        "question_eval": question_eval,
        "grounded_report": grounded_report,
    }, 24)
    save_json(scorecard, out / "v14_rag_max_scorecard.json")

    return {
        "chunks": chunks,
        "index_manifest": index.manifest,
        "corpus_analysis": corpus_analysis,
        "retrieval_eval": retrieval_eval,
        "question_eval": question_eval,
        "grounded_report": grounded_report,
        "answer_set": answer_set,
        "scorecard": scorecard,
    }
