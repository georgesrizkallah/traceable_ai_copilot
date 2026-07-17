"""v0.14 RAG answer engine for project/code questions.

This is an intentionally conservative answer engine. It answers only from the
retrieved chunks and exposes every citation. In production this module would be
where an LLM is called with a strict prompt and citation schema; the prototype
keeps it deterministic so tests are repeatable.
"""

from __future__ import annotations

from typing import Any

from .rag_corpus import stable_hash
from .rag_grounding import lint_answer_grounding
from .rag_index import HybridRagIndex


class ConservativeRagAnswerEngine:
    def __init__(self, index: HybridRagIndex, *, top_k: int = 5):
        self.index = index
        self.top_k = top_k

    def answer(self, question: str) -> dict[str, Any]:
        hits = self.index.search(question, top_k=self.top_k)
        if not hits:
            return {
                "question": question,
                "answer": "I could not retrieve sufficient clause evidence from the current demo corpus.",
                "citations": [],
                "groundedness_score": 1.0,
                "unsupported_claims": [],
                "rag_trace": {"retrieved_chunk_ids": [], "answer_hash": stable_hash(question, 16)},
            }
        lines = ["Based on the retrieved demo corpus:"]
        for hit in hits[:3]:
            chunk = hit["chunk"]
            lines.append(f"- {chunk.get('title')} ({chunk.get('clause_reference') or chunk.get('rule_id')}): {chunk.get('text')} [{chunk.get('chunk_id')}]")
        lines.append("This is prototype evidence only, not a legal compliance determination.")
        answer = "\n".join(lines)
        unsupported = lint_answer_grounding(answer, hits)
        return {
            "question": question,
            "answer": answer,
            "citations": [
                {
                    "chunk_id": h["chunk"].get("chunk_id"),
                    "rank": h.get("rank"),
                    "score": h.get("score"),
                    "clause_reference": h["chunk"].get("clause_reference"),
                    "rule_id": h["chunk"].get("rule_id"),
                    "source_type": h["chunk"].get("source_type"),
                }
                for h in hits
            ],
            "groundedness_score": round(max(0.0, 1.0 - len(unsupported) / 4), 4),
            "unsupported_claims": unsupported,
            "rag_trace": {
                "index_hash": self.index.manifest.get("index_hash"),
                "retrieved_chunk_ids": [h["chunk"].get("chunk_id") for h in hits],
                "answer_hash": stable_hash(answer, 16),
            },
        }


def answer_question_set(question_set: list[dict[str, Any]], index: HybridRagIndex) -> dict[str, Any]:
    engine = ConservativeRagAnswerEngine(index=index, top_k=5)
    answers = [engine.answer(q.get("question", "")) | {"question_id": q.get("question_id")} for q in question_set]
    return {
        "answer_set_version": "v0.14-conservative-rag-answer-set",
        "answer_count": len(answers),
        "avg_groundedness_score": round(sum(a.get("groundedness_score", 0) for a in answers) / max(len(answers), 1), 4),
        "answers": answers,
    }
