"""Transparent clause retrieval layer.

For market positioning, retrieval must be explainable. This prototype uses
reference-first matching and keyword fallback. A production version would replace
this with hybrid BM25/vector retrieval over licensed code corpora, while keeping
these same evidence fields.
"""

from __future__ import annotations

import re
from typing import Any

TOKEN_RE = re.compile(r"[A-Za-z0-9_.-]+")


def tokenize(text: str) -> set[str]:
    return {t.lower() for t in TOKEN_RE.findall(text or "")}


class ClauseRetriever:
    """Retrieve clause snippets by reference or keyword overlap."""

    def __init__(self, clauses: list[dict[str, Any]]):
        self.clauses = clauses
        self.by_ref = {c.get("clause_reference"): c for c in clauses}

    def get_by_reference(self, clause_reference: str | None) -> dict[str, Any] | None:
        if not clause_reference:
            return None
        return self.by_ref.get(clause_reference)

    def search(self, query: str, limit: int = 3) -> list[dict[str, Any]]:
        q_tokens = tokenize(query)
        scored: list[tuple[int, dict[str, Any]]] = []
        for clause in self.clauses:
            haystack = " ".join(str(clause.get(k, "")) for k in ["clause_reference", "title", "text", "rule_id"])
            score = len(q_tokens & tokenize(haystack))
            if score:
                c = dict(clause)
                c["retrieval_score"] = score
                scored.append((score, c))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [clause for _, clause in scored[:limit]]

    def attach_clause(self, finding: dict[str, Any]) -> dict[str, Any]:
        """Return a copy of the finding with clause text attached."""
        enriched = dict(finding)
        clause = self.get_by_reference(finding.get("clause_reference"))
        retrieval_method = "clause_reference"
        if clause is None:
            hits = self.search(" ".join([str(finding.get("rule_name", "")), str(finding.get("message", ""))]), limit=1)
            clause = hits[0] if hits else None
            retrieval_method = "keyword_fallback"
        if clause:
            enriched["clause"] = {
                "reference": clause.get("clause_reference"),
                "title": clause.get("title"),
                "text": clause.get("text"),
                "source_type": clause.get("source_type"),
                "source_note": clause.get("source_note"),
                "retrieval_method": retrieval_method,
                "retrieval_score": clause.get("retrieval_score", 1 if retrieval_method == "clause_reference" else 0),
            }
        return enriched
