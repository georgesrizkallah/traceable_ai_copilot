"""v0.16 answer and span-level citation contracts."""

from __future__ import annotations

from typing import Any

from .rag_corpus import stable_hash, tokenize


def build_span_citation_contract(retrieval_traces: dict[str, Any]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for trace in retrieval_traces.get("traces", []):
        fid = trace.get("finding_id")
        for hit in trace.get("hits", []):
            chunk = hit.get("chunk", {})
            text = str(chunk.get("text", ""))
            excerpt = _excerpt(text)
            rows.append({
                "finding_id": fid,
                "chunk_id": chunk.get("chunk_id"),
                "rule_id": chunk.get("rule_id"),
                "clause_reference": chunk.get("clause_reference"),
                "excerpt": excerpt,
                "excerpt_hash": stable_hash(excerpt, 16),
                "source_hash": stable_hash(text, 16),
                "citation_is_span_grounded": bool(excerpt and excerpt in text),
                "token_support_count": len(tokenize(excerpt)),
            })
    grounded = sum(1 for r in rows if r["citation_is_span_grounded"])
    return {
        "contract_version": "v0.16-span-citation-contract",
        "span_count": len(rows),
        "grounded_span_count": grounded,
        "grounded_span_rate": round(grounded / max(len(rows), 1), 4),
        "min_token_support_count": min((r["token_support_count"] for r in rows), default=0),
        "spans": rows,
        "contract_status": "span_grounded" if grounded == len(rows) and rows else "needs_span_review",
        "contract_hash": stable_hash(rows, 20),
    }


def build_rag_hallucination_firewall(answer_set: dict[str, Any], retrieval_traces: dict[str, Any]) -> dict[str, Any]:
    allowed_rules = set()
    allowed_clauses = set()
    for trace in retrieval_traces.get("traces", []):
        for hit in trace.get("hits", []):
            chunk = hit.get("chunk", {})
            if chunk.get("rule_id"):
                allowed_rules.add(str(chunk.get("rule_id")))
            if chunk.get("clause_reference"):
                allowed_clauses.add(str(chunk.get("clause_reference")))
    blocks: list[dict[str, Any]] = []
    for ans in answer_set.get("answers", []):
        cited_rules = {str(c.get("rule_id")) for c in ans.get("citations", []) if c.get("rule_id")}
        cited_clauses = {str(c.get("clause_reference")) for c in ans.get("citations", []) if c.get("clause_reference")}
        unsupported_rules = sorted(cited_rules - allowed_rules)
        unsupported_clauses = sorted(cited_clauses - allowed_clauses)
        should_block = bool(unsupported_rules or unsupported_clauses or not ans.get("citations"))
        blocks.append({
            "question_id": ans.get("question_id"),
            "should_block": should_block,
            "unsupported_rules": unsupported_rules,
            "unsupported_clauses": unsupported_clauses,
            "policy": "answer_must_be_regenerated_or_return_insufficient_evidence" if should_block else "allow_with_citations",
        })
    block_count = sum(1 for b in blocks if b["should_block"])
    return {
        "firewall_version": "v0.16-rag-hallucination-firewall",
        "answer_count": len(blocks),
        "blocked_answer_count": block_count,
        "allow_rate": round((len(blocks) - block_count) / max(len(blocks), 1), 4),
        "blocks": blocks,
        "firewall_status": "all_answers_allowed" if block_count == 0 else "blocked_unsupported_answers",
        "firewall_hash": stable_hash(blocks, 20),
    }


def _excerpt(text: str, max_chars: int = 160) -> str:
    clean = " ".join((text or "").split())
    return clean[:max_chars]
