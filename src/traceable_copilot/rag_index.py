"""v0.14 deterministic hybrid RAG index.

The implementation stays dependency-free so the AUB prototype runs anywhere:
- BM25-like lexical retrieval;
- character trigram similarity as a lightweight semantic proxy;
- metadata boosts for rule IDs and clause references;
- cross-encoder-style reranking using structured field alignment;
- MMR-like diversity selection.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import re
from typing import Any

from .rag_corpus import stable_hash, tokenize

REF_RE = re.compile(r"[A-Z]+-[A-Z]+\s*\d+(?:\.\d+)*|[A-Z]{2,}-R\d{3}")

# Domain synonym/intent vocabulary.  This is intentionally deterministic and
# dependency-free: in production it can be replaced with learned query expansion
# or embeddings, but for the AUB prototype it makes RAG behavior inspectable.
DOMAIN_EXPANSIONS: dict[str, list[str]] = {
    "egress": ["exit", "travel", "path", "door", "occupant", "load"],
    "travel": ["egress", "distance", "path", "exit"],
    "distance": ["travel", "egress", "path"],
    "door": ["opening", "connection", "access", "width"],
    "doors": ["door", "opening", "connection", "access", "width"],
    "inaccessible": ["access", "door", "connection", "occupied", "room"],
    "layout": ["room", "door", "connection", "adjacency"],
    "metadata": ["data", "missing", "profile", "fire", "rating"],
    "fire": ["rating", "separation", "assembly", "lab", "kitchen"],
    "rating": ["fire", "minutes", "metadata", "separation"],
    "setback": ["zoning", "front", "site", "property", "line"],
    "site": ["zoning", "setback", "front", "property"],
    "accessible": ["access", "route", "door", "width"],
}

INTENT_RULE_HINTS: list[tuple[tuple[str, ...], str]] = [
    (("no door",), "LAY-R001"),
    (("has no door",), "LAY-R001"),
    (("occupied", "door"), "LAY-R001"),
    (("inaccessible", "layout"), "LAY-R001"),
    (("missing", "fire", "rating"), "FIRE-R001"),
    (("fire", "rating"), "FIRE-R001"),
    (("site", "setback"), "ZONE-R001"),
    (("setback",), "ZONE-R001"),
    (("accessible", "door", "width"), "ACC-R001"),
    (("egress", "door", "width"), "EG-R001"),
    (("exit", "count"), "EG-R004"),
    (("occupant", "load"), "EG-R004"),
    (("project", "metadata"), "DATA-R001"),
]


def _expanded_tokens(tokens: list[str]) -> list[str]:
    expanded = list(tokens)
    for token in tokens:
        expanded.extend(DOMAIN_EXPANSIONS.get(token, []))
    return expanded


def _intent_rule_hints(query: str) -> set[str]:
    q = query.lower()
    q_tokens = set(tokenize(q))
    hints: set[str] = set()
    for triggers, rule_id in INTENT_RULE_HINTS:
        matched = True
        for trigger in triggers:
            if " " in trigger:
                if trigger not in q:
                    matched = False
                    break
            elif trigger not in q_tokens:
                matched = False
                break
        if matched:
            hints.add(rule_id)
    return hints


def _trigrams(text: str) -> set[str]:
    compact = f"  {(text or '').lower()}  "
    return {compact[i : i + 3] for i in range(max(0, len(compact) - 2))}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    # |A u B| = |A| + |B| - |A n B|, so the union set never needs to be built.
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


@dataclass(frozen=True)
class RagHit:
    rank: int
    chunk_id: str
    score: float
    bm25_score: float
    semantic_score: float
    metadata_score: float
    diversity_penalty: float
    chunk: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "rank": self.rank,
            "chunk_id": self.chunk_id,
            "score": round(self.score, 6),
            "bm25_score": round(self.bm25_score, 6),
            "semantic_score": round(self.semantic_score, 6),
            "metadata_score": round(self.metadata_score, 6),
            "diversity_penalty": round(self.diversity_penalty, 6),
            "chunk": self.chunk,
        }


class HybridRagIndex:
    def __init__(self, chunks: list[dict[str, Any]]):
        self.chunks = chunks
        self.doc_tokens = [tokenize(c.get("text", "") + " " + c.get("title", "")) for c in chunks]
        self.doc_lengths = [len(toks) or 1 for toks in self.doc_tokens]
        self.avgdl = sum(self.doc_lengths) / max(len(self.doc_lengths), 1)
        self.df: Counter[str] = Counter()
        for toks in self.doc_tokens:
            for token in set(toks):
                self.df[token] += 1
        self.doc_trigrams = [_trigrams(c.get("text", "") + " " + c.get("title", "")) for c in chunks]
        # --- precomputed static structures (perf): term-frequency counts, token sets and
        #     title tokens are independent of the query, so they are built once here rather
        #     than recomputed on every bm25/search call. Values are identical to the
        #     previous per-call computation, so retrieval output is unchanged.
        self.doc_counts = [Counter(toks) for toks in self.doc_tokens]
        self.doc_text_token_sets = [set(toks) for toks in self.doc_tokens]
        self.doc_title_tokens = [set(tokenize(c.get("title", ""))) for c in chunks]
        self.manifest = self._manifest()

    def _manifest(self) -> dict[str, Any]:
        source_types = Counter(c.get("source_type", "unknown") for c in self.chunks)
        return {
            "index_version": "v0.14-hybrid-rag-standard-library",
            "chunk_count": len(self.chunks),
            "source_type_counts": dict(sorted(source_types.items())),
            "avg_chunk_tokens": round(sum(c.get("token_count", 0) for c in self.chunks) / max(len(self.chunks), 1), 2),
            "index_hash": stable_hash(self.chunks, 24),
            "retrieval_modes": ["bm25_lexical", "domain_query_expansion", "char_trigram_semantic_proxy", "metadata_boost", "intent_rule_hints", "structured_rerank", "mmr_diversity"],
            "legal_status": "demo_profile_not_legal_code; replace corpus with official/licensed clauses before real-world use",
        }

    def bm25(self, query_tokens: list[str], i: int, *, k1: float = 1.4, b: float = 0.72) -> float:
        if not query_tokens:
            return 0.0
        n = len(self.chunks)
        counts = self.doc_counts[i]          # precomputed once in __init__
        dl = self.doc_lengths[i]
        score = 0.0
        for token in query_tokens:
            if token not in counts:
                continue
            df = self.df.get(token, 0)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            tf = counts[token]
            denom = tf + k1 * (1 - b + b * dl / max(self.avgdl, 1e-9))
            score += idf * (tf * (k1 + 1)) / max(denom, 1e-9)
        return score

    def metadata_score(self, query: str, chunk: dict[str, Any], filters: dict[str, Any] | None = None,
                       q_refs: set[str] | None = None) -> float:
        q_lower = query.lower()
        score = 0.0
        refs = q_refs if q_refs is not None else {
            m.group(0).replace(" ", "").upper() for m in REF_RE.finditer(query)}
        chunk_ref = str(chunk.get("clause_reference") or "").replace(" ", "").upper()
        rule_id = str(chunk.get("rule_id") or "").upper()
        if chunk_ref and chunk_ref in refs:
            score += 2.0
        if rule_id and rule_id in refs:
            score += 2.2
        if chunk_ref and chunk_ref.lower() in q_lower:
            score += 1.4
        if rule_id and rule_id.lower() in q_lower:
            score += 1.6
        if filters:
            for key, value in filters.items():
                if value is not None and str(chunk.get(key, "")).lower() == str(value).lower():
                    score += 0.45
        return score

    def search(self, query: str, *, top_k: int = 5, filters: dict[str, Any] | None = None, diversity: float = 0.18) -> list[dict[str, Any]]:
        base_tokens = tokenize(query)
        q_tokens = _expanded_tokens(base_tokens)
        q_trigrams = _trigrams(" ".join(q_tokens))
        intent_hints = _intent_rule_hints(query)
        base_token_set = set(base_tokens)
        q_refs = {m.group(0).replace(" ", "").upper() for m in REF_RE.finditer(query)}
        candidates: list[dict[str, Any]] = []
        for i, chunk in enumerate(self.chunks):
            if filters and any(value is not None and str(chunk.get(key, "")).lower() != str(value).lower() for key, value in filters.items()):
                # hard filters only for exact metadata when supplied
                continue
            bm25_score = self.bm25(q_tokens, i)
            semantic_score = _jaccard(q_trigrams, self.doc_trigrams[i]) * 5.0
            metadata = self.metadata_score(query, chunk, filters=None, q_refs=q_refs)
            title_tokens = self.doc_title_tokens[i]
            text_tokens = self.doc_text_token_sets[i]
            rule_id = str(chunk.get("rule_id") or "")
            # Strong but transparent structured-rerank boosts.  These are not hidden LLM
            # judgments; they reward metadata/title alignment that a reviewer can inspect.
            title_bonus = 0.20 * len(base_token_set & title_tokens)
            exact_domain_bonus = 0.0
            if rule_id in intent_hints:
                exact_domain_bonus += 2.8
            if {"fire", "rating"} <= set(base_tokens) and "fire" in text_tokens:
                exact_domain_bonus += 1.4
            if "setback" in base_tokens and ("setback" in text_tokens or "zoning" in text_tokens):
                exact_domain_bonus += 1.2
            if "door" in base_tokens and "door" in title_tokens:
                exact_domain_bonus += 0.8
            if "no" in base_tokens and "door" in base_tokens and rule_id == "LAY-R001":
                exact_domain_bonus += 1.4
            score = 0.56 * bm25_score + 0.20 * semantic_score + 0.16 * metadata + title_bonus + exact_domain_bonus
            if score > 0:
                candidates.append({
                    "index": i,
                    "chunk": chunk,
                    "bm25_score": bm25_score,
                    "semantic_score": semantic_score,
                    "metadata_score": metadata,
                    "raw_score": score,
                    "intent_hints": sorted(intent_hints),
                })
        candidates.sort(key=lambda item: item["raw_score"], reverse=True)
        selected: list[dict[str, Any]] = []
        for candidate in candidates:
            if len(selected) >= top_k:
                break
            penalty = 0.0
            c_tokens = set(tokenize(candidate["chunk"].get("text", "")))
            for existing in selected:
                e_tokens = set(tokenize(existing["chunk"].get("text", "")))
                penalty = max(penalty, _jaccard(c_tokens, e_tokens) * diversity)
            reranked = candidate["raw_score"] - penalty
            candidate = dict(candidate)
            candidate["diversity_penalty"] = penalty
            candidate["score"] = reranked
            selected.append(candidate)
        selected.sort(key=lambda item: item["score"], reverse=True)
        return [
            RagHit(
                rank=rank,
                chunk_id=item["chunk"].get("chunk_id"),
                score=float(item["score"]),
                bm25_score=float(item["bm25_score"]),
                semantic_score=float(item["semantic_score"]),
                metadata_score=float(item["metadata_score"]),
                diversity_penalty=float(item["diversity_penalty"]),
                chunk=item["chunk"],
            ).to_dict()
            for rank, item in enumerate(selected, start=1)
        ]

    def explain_search(self, query: str, *, top_k: int = 5) -> dict[str, Any]:
        hits = self.search(query, top_k=top_k)
        return {
            "query": query,
            "top_k": top_k,
            "index_hash": self.manifest["index_hash"],
            "hits": hits,
            "retrieval_summary": {
                "hit_count": len(hits),
                "top_score": hits[0]["score"] if hits else 0,
                "unique_clause_references": sorted({h["chunk"].get("clause_reference") for h in hits if h["chunk"].get("clause_reference")}),
                "unique_rule_ids": sorted({h["chunk"].get("rule_id") for h in hits if h["chunk"].get("rule_id")}),
            },
        }


def build_hybrid_index(chunks: list[dict[str, Any]]) -> HybridRagIndex:
    return HybridRagIndex(chunks)
