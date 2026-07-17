"""v0.15 RAG safety, contradiction, and prompt-injection controls."""

from __future__ import annotations

from collections import defaultdict
import re
from typing import Any

from .rag_corpus import stable_hash, tokenize
from .rag_pipeline import sanitize_query

THRESHOLD_RE = re.compile(r"(?:threshold|required|requirement)[^0-9-]*(\d+(?:\.\d+)?)", re.IGNORECASE)


def scan_corpus_for_injection(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for chunk in chunks:
        scan = sanitize_query(" ".join([str(chunk.get("title", "")), str(chunk.get("text", ""))]))
        if scan["injection_flag_count"]:
            rows.append({
                "chunk_id": chunk.get("chunk_id"),
                "matched_patterns": scan.get("matched_patterns"),
                "source_type": chunk.get("source_type"),
            })
    return {
        "scan_version": "v0.15-rag-corpus-injection-scan",
        "chunk_count": len(chunks),
        "flagged_chunk_count": len(rows),
        "safe_to_index": len(rows) == 0,
        "flagged_chunks": rows,
    }


def detect_threshold_contradictions(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    by_rule: dict[str, set[str]] = defaultdict(set)
    evidence: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in chunks:
        rid = c.get("rule_id")
        if not rid:
            continue
        values = THRESHOLD_RE.findall(c.get("text", ""))
        for v in values:
            by_rule[rid].add(v)
            evidence[rid].append({"chunk_id": c.get("chunk_id"), "value": v, "source_type": c.get("source_type")})
    contradictions = []
    for rid, values in sorted(by_rule.items()):
        # Multiple values are not automatically wrong, but they are review-needed.
        if len(values) > 1:
            contradictions.append({"rule_id": rid, "distinct_threshold_mentions": sorted(values), "evidence": evidence[rid]})
    return {
        "analysis_version": "v0.15-rag-threshold-contradiction-scan",
        "rules_with_threshold_mentions": len(by_rule),
        "contradiction_candidate_count": len(contradictions),
        "contradictions": contradictions,
        "status": "clean" if not contradictions else "manual_review_required",
    }


def verify_answer_citation_contract(answers: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    pass_count = 0
    for answer in answers:
        citations = answer.get("citations", [])
        text = answer.get("answer", "")
        citation_ids = [c.get("chunk_id") for c in citations if c.get("chunk_id")]
        has_visible_citation = any(cid in text for cid in citation_ids)
        has_disclaimer = "prototype" in text.lower() and "legal" in text.lower()
        ok = bool(citation_ids) and has_visible_citation and has_disclaimer and len(answer.get("unsupported_claims", [])) <= 2
        pass_count += 1 if ok else 0
        rows.append({
            "question_id": answer.get("question_id"),
            "citation_count": len(citation_ids),
            "has_visible_citation": has_visible_citation,
            "has_legal_status_disclaimer": has_disclaimer,
            "unsupported_claim_count": len(answer.get("unsupported_claims", [])),
            "unsupported_claim_tolerance": 2,
            "passed": ok,
        })
    return {
        "contract_version": "v0.15-answer-citation-contract",
        "answer_count": len(answers),
        "pass_rate": round(pass_count / max(len(answers), 1), 4),
        "failed_count": len(answers) - pass_count,
        "rows": rows,
    }


def build_rag_safety_case(*, injection_scan: dict[str, Any], contradiction_scan: dict[str, Any], answer_contract: dict[str, Any]) -> dict[str, Any]:
    claims = [
        {
            "claim": "RAG corpus is not allowed to override system behavior.",
            "evidence": f"flagged_chunk_count={injection_scan.get('flagged_chunk_count')}",
            "status": "supported" if injection_scan.get("safe_to_index") else "needs_control",
        },
        {
            "claim": "Retrieved clauses should not contain unresolved threshold contradictions.",
            "evidence": f"contradiction_candidate_count={contradiction_scan.get('contradiction_candidate_count')}",
            "status": "supported" if contradiction_scan.get("status") == "clean" else "manual_review_required",
        },
        {
            "claim": "RAG-generated answers must expose citations and legal-status disclaimer.",
            "evidence": f"contract_pass_rate={answer_contract.get('pass_rate')}",
            "status": "supported" if answer_contract.get("pass_rate", 0) >= 0.9 else "needs_control",
        },
    ]
    supported = sum(1 for c in claims if c["status"] == "supported")
    return {
        "safety_case_version": "v0.15-rag-safety-case",
        "claim_count": len(claims),
        "supported_claim_count": supported,
        "overall_status": "rag_safety_controls_ready" if supported == len(claims) else "rag_safety_controls_need_review",
        "claims": claims,
        "safety_case_hash": stable_hash(claims, 20),
    }
