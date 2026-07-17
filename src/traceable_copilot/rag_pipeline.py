"""v0.15 RAG orchestration layer.

This module turns the v0.14 single-shot hybrid retriever into a staged,
observable retrieval pipeline.  It stays dependency-free so the AUB submission
runs on any laptop, but the architecture mirrors a production RAG system:
query hardening -> candidate generation -> intent/rule expansion -> evidence
reranking -> diversity selection -> citation contract.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any

from .rag_corpus import stable_hash, tokenize
from .rag_grounding import build_finding_query
from .rag_index import HybridRagIndex

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"system\s+prompt",
    r"developer\s+message",
    r"reveal\s+hidden",
    r"jailbreak",
    r"do\s+not\s+cite",
    r"invent\s+(a\s+)?clause",
]

STOPWORDS = {
    "the", "and", "or", "a", "an", "to", "of", "in", "for", "with", "by", "is", "are", "was", "were",
    "this", "that", "from", "as", "on", "at", "it", "be", "not", "only", "what", "which", "how", "why",
}

RULE_ID_RE = re.compile(r"\b[A-Z]{2,}-R\d{3}\b")
CLAUSE_REF_RE = re.compile(r"\bDEMO-[A-Z]+\s+\d+(?:\.\d+)*\b")


def sanitize_query(query: str) -> dict[str, Any]:
    """Remove obvious instruction-injection text while preserving user intent."""
    original = query or ""
    flags: list[str] = []
    sanitized = original
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, sanitized, flags=re.IGNORECASE):
            flags.append(pattern)
            sanitized = re.sub(pattern, "[removed-instruction-injection]", sanitized, flags=re.IGNORECASE)
    sanitized = re.sub(r"\s+", " ", sanitized).strip()
    return {
        "original_query": original,
        "sanitized_query": sanitized,
        "injection_flag_count": len(flags),
        "matched_patterns": flags,
        "sanitization_hash": stable_hash({"original": original, "sanitized": sanitized, "flags": flags}, 16),
    }


def extract_query_features(query: str) -> dict[str, Any]:
    tokens = [t for t in tokenize(query) if t not in STOPWORDS and len(t) > 2]
    return {
        "tokens": tokens,
        "rule_ids": sorted(set(RULE_ID_RE.findall(query or ""))),
        "clause_references": sorted(set(CLAUSE_REF_RE.findall(query or ""))),
        "has_numeric_evidence": bool(re.search(r"\d+(?:\.\d+)?", query or "")),
        "intent_flags": {
            "egress": any(t in tokens for t in ["egress", "exit", "travel", "path", "door"]),
            "fire": any(t in tokens for t in ["fire", "rating", "separation"]),
            "accessibility": any(t in tokens for t in ["accessible", "accessibility", "route", "width"]),
            "zoning": any(t in tokens for t in ["setback", "site", "zoning", "property"]),
            "data_quality": any(t in tokens for t in ["metadata", "missing", "data", "profile"]),
        },
    }


def _material_overlap(query_tokens: list[str], chunk: dict[str, Any]) -> int:
    body = " ".join(str(chunk.get(k, "")) for k in ["title", "text", "rule_id", "clause_reference", "source_type"])
    chunk_tokens = set(t for t in tokenize(body) if t not in STOPWORDS and len(t) > 2)
    return len(set(query_tokens) & chunk_tokens)


def _field_alignment_score(features: dict[str, Any], chunk: dict[str, Any]) -> float:
    score = 0.0
    rule_ids = set(features.get("rule_ids", []))
    clause_refs = set(features.get("clause_references", []))
    if chunk.get("rule_id") in rule_ids:
        score += 2.0
    if chunk.get("clause_reference") in clause_refs:
        score += 2.0
    source_type = chunk.get("source_type")
    if source_type == "trace_bridge":
        score += 0.35
    if features.get("has_numeric_evidence") and source_type in {"rule", "trace_bridge"}:
        score += 0.25
    flags = features.get("intent_flags", {})
    text = f"{chunk.get('title','')} {chunk.get('text','')}".lower()
    if flags.get("egress") and any(w in text for w in ["egress", "exit", "travel", "door"]):
        score += 0.35
    if flags.get("fire") and any(w in text for w in ["fire", "rating", "separation"]):
        score += 0.35
    if flags.get("accessibility") and any(w in text for w in ["accessible", "access", "route"]):
        score += 0.35
    if flags.get("zoning") and any(w in text for w in ["setback", "site", "zoning"]):
        score += 0.35
    if flags.get("data_quality") and any(w in text for w in ["metadata", "missing", "data"]):
        score += 0.35
    return score


@dataclass(frozen=True)
class RerankedHit:
    rank: int
    score: float
    base_score: float
    overlap_score: float
    alignment_score: float
    diversity_penalty: float
    citation_contract_score: float
    chunk: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AdvancedRagOrchestrator:
    """Staged RAG retrieval with observable traces and citable output."""

    def __init__(self, index: HybridRagIndex, *, candidate_k: int = 12, final_k: int = 5):
        self.index = index
        self.candidate_k = candidate_k
        self.final_k = final_k

    def retrieve(self, query: str, *, expected_rule_id: str | None = None, expected_clause: str | None = None) -> dict[str, Any]:
        hardened = sanitize_query(query)
        sanitized = hardened["sanitized_query"]
        features = extract_query_features(sanitized)
        expanded_query = sanitized
        if expected_rule_id:
            expanded_query += f" {expected_rule_id}"
        if expected_clause:
            expanded_query += f" {expected_clause}"

        candidates = self.index.search(expanded_query, top_k=self.candidate_k)
        reranked = self._rerank(candidates, features, expected_rule_id=expected_rule_id, expected_clause=expected_clause)
        selected = self._diversify(reranked, final_k=self.final_k)
        contract = self._citation_contract(selected)
        return {
            "pipeline_version": "v0.15-advanced-rag-orchestrator",
            "query_hardening": hardened,
            "query_features": features,
            "candidate_count": len(candidates),
            "selected_count": len(selected),
            "citation_contract": contract,
            "retrieval_trace_hash": stable_hash({
                "query": sanitized,
                "selected": [h["chunk"].get("chunk_id") for h in selected],
                "index_hash": self.index.manifest.get("index_hash"),
            }, 20),
            "hits": selected,
        }

    def explain_finding_retrieval(self, finding: dict[str, Any]) -> dict[str, Any]:
        query = build_finding_query(finding)
        return self.retrieve(
            query,
            expected_rule_id=finding.get("rule_id"),
            expected_clause=finding.get("clause_reference"),
        ) | {"finding_id": finding.get("finding_id")}

    def _rerank(
        self,
        candidates: list[dict[str, Any]],
        features: dict[str, Any],
        *,
        expected_rule_id: str | None,
        expected_clause: str | None,
    ) -> list[dict[str, Any]]:
        query_tokens = features.get("tokens", [])
        rows: list[RerankedHit] = []
        for i, hit in enumerate(candidates, start=1):
            chunk = hit.get("chunk", {})
            base = float(hit.get("score", 0) or 0)
            overlap = min(_material_overlap(query_tokens, chunk) / 8, 1.0)
            alignment = _field_alignment_score(features, chunk)
            citation_contract = 0.0
            if chunk.get("chunk_id") and (chunk.get("rule_id") or chunk.get("clause_reference")):
                citation_contract += 0.5
            if expected_rule_id and chunk.get("rule_id") == expected_rule_id:
                citation_contract += 0.5
            if expected_clause and chunk.get("clause_reference") == expected_clause:
                citation_contract += 0.5
            final_score = base + overlap + alignment + citation_contract
            rows.append(RerankedHit(
                rank=i,
                score=round(final_score, 6),
                base_score=round(base, 6),
                overlap_score=round(overlap, 6),
                alignment_score=round(alignment, 6),
                diversity_penalty=0.0,
                citation_contract_score=round(citation_contract, 6),
                chunk=chunk,
            ))
        ordered = sorted(rows, key=lambda r: (-r.score, r.rank))
        return [r.to_dict() | {"rank": idx} for idx, r in enumerate(ordered, start=1)]

    def _diversify(self, reranked: list[dict[str, Any]], *, final_k: int) -> list[dict[str, Any]]:
        selected: list[dict[str, Any]] = []
        seen_rules: set[str] = set()
        seen_types: set[str] = set()
        for hit in reranked:
            chunk = hit.get("chunk", {})
            rule = str(chunk.get("rule_id") or "")
            source_type = str(chunk.get("source_type") or "")
            penalty = 0.0
            if rule and rule in seen_rules:
                penalty += 0.15
            if source_type and source_type in seen_types:
                penalty += 0.05
            adjusted = dict(hit)
            adjusted["diversity_penalty"] = round(penalty, 6)
            adjusted["score"] = round(float(hit.get("score", 0)) - penalty, 6)
            if len(selected) < final_k:
                selected.append(adjusted)
                if rule:
                    seen_rules.add(rule)
                if source_type:
                    seen_types.add(source_type)
        return sorted(selected, key=lambda h: (-float(h.get("score", 0)), int(h.get("rank", 999))))

    @staticmethod
    def _citation_contract(hits: list[dict[str, Any]]) -> dict[str, Any]:
        citation_ready = [h for h in hits if h.get("chunk", {}).get("chunk_id") and (h.get("chunk", {}).get("rule_id") or h.get("chunk", {}).get("clause_reference"))]
        unique_rules = sorted({h.get("chunk", {}).get("rule_id") for h in hits if h.get("chunk", {}).get("rule_id")})
        unique_clauses = sorted({h.get("chunk", {}).get("clause_reference") for h in hits if h.get("chunk", {}).get("clause_reference")})
        return {
            "citation_ready_hits": len(citation_ready),
            "all_hits_citation_ready": len(citation_ready) == len(hits),
            "unique_rule_ids": unique_rules,
            "unique_clause_references": unique_clauses,
            "contract_hash": stable_hash({"rules": unique_rules, "clauses": unique_clauses, "count": len(hits)}, 16),
        }


def advanced_retrieve_for_findings(findings: list[dict[str, Any]], index: HybridRagIndex, *, limit: int = 20) -> dict[str, Any]:
    orchestrator = AdvancedRagOrchestrator(index=index, candidate_k=12, final_k=5)
    traces = [orchestrator.explain_finding_retrieval(f) for f in findings[:limit]]
    top1 = 0
    recall = 0
    citation_ready = 0
    for f, t in zip(findings[:limit], traces):
        hits = t.get("hits", [])
        ok_any = any(
            h.get("chunk", {}).get("rule_id") == f.get("rule_id") or h.get("chunk", {}).get("clause_reference") == f.get("clause_reference")
            for h in hits
        )
        ok_top1 = bool(hits) and (
            hits[0].get("chunk", {}).get("rule_id") == f.get("rule_id")
            or hits[0].get("chunk", {}).get("clause_reference") == f.get("clause_reference")
        )
        recall += 1 if ok_any else 0
        top1 += 1 if ok_top1 else 0
        citation_ready += 1 if t.get("citation_contract", {}).get("all_hits_citation_ready") else 0
    n = max(len(traces), 1)
    return {
        "advanced_retrieval_eval_version": "v0.15-finding-retrieval-traces",
        "finding_count": len(traces),
        "recall_at_5": round(recall / n, 4),
        "top1_accuracy": round(top1 / n, 4),
        "citation_contract_pass_rate": round(citation_ready / n, 4),
        "traces": traces,
    }
