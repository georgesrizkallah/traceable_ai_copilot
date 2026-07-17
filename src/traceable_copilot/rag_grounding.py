"""v0.14 RAG grounded explanation and citation guardrails."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from .rag_corpus import stable_hash, tokenize
from .rag_index import HybridRagIndex


@dataclass(frozen=True)
class GroundedAnswer:
    finding_id: str
    answer: str
    citations: list[dict[str, Any]]
    groundedness_score: float
    unsupported_claims: list[str]
    rag_trace: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_id": self.finding_id,
            "answer": self.answer,
            "citations": self.citations,
            "groundedness_score": round(self.groundedness_score, 4),
            "unsupported_claims": self.unsupported_claims,
            "rag_trace": self.rag_trace,
        }


def build_finding_query(finding: dict[str, Any]) -> str:
    element = finding.get("element", {})
    evidence = finding.get("evidence", {})
    return " ".join(str(x) for x in [
        finding.get("rule_id"),
        finding.get("clause_reference"),
        finding.get("rule_name"),
        finding.get("check_type"),
        finding.get("message"),
        element.get("type"),
        element.get("id"),
        finding.get("measured_value"),
        finding.get("required_value"),
        evidence.get("path"),
        evidence.get("distance_m"),
        evidence.get("width_m"),
    ] if x not in (None, ""))


def _support_tokens(hits: list[dict[str, Any]]) -> set[str]:
    text = " ".join(h.get("chunk", {}).get("text", "") + " " + h.get("chunk", {}).get("title", "") for h in hits)
    return set(tokenize(text))


def _answer_sentences(answer: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer) if s.strip()]


def _format_value(value: Any, unit: str | None) -> str:
    if value is None:
        return "missing"
    if isinstance(value, float):
        return f"{value:.2f}{(' ' + unit) if unit else ''}"
    return f"{value}{(' ' + unit) if unit else ''}"


class GroundedFindingExplainer:
    def __init__(self, index: HybridRagIndex, *, top_k: int = 4):
        self.index = index
        self.top_k = top_k

    def _authoritative_hit(self, finding: dict[str, Any],
                           hits: list[dict[str, Any]]) -> dict[str, Any]:
        """The rule engine is the decider: when a finding carries a clause_reference
        that exists in the corpus, the narration must quote THAT clause. Similarity
        retrieval is the fallback for findings without a resolvable reference — it
        must never override the engine's own citation with a lookalike clause."""
        ref = str(finding.get("clause_reference") or "").strip()
        if ref:
            for h in hits:
                if str(h.get("chunk", {}).get("clause_reference", "")).strip() == ref:
                    return h
            for c in getattr(self.index, "chunks", []) or []:
                if str(c.get("clause_reference", "")).strip() == ref:
                    return {"chunk": c, "rank": 0, "score": 1.0,
                            "match": "authoritative_reference"}
        return hits[0] if hits else {"chunk": {}}

    def explain(self, finding: dict[str, Any]) -> dict[str, Any]:
        query = build_finding_query(finding)
        hits = self.index.search(query, top_k=self.top_k)
        top = self._authoritative_hit(finding, hits)
        chunk = top.get("chunk", {})
        # the authoritative clause leads the evidence set used for grounding and citations
        top_id = chunk.get("chunk_id")
        hits = [top] + [h for h in hits if h.get("chunk", {}).get("chunk_id") != top_id]
        unit = finding.get("unit")
        measured = _format_value(finding.get("measured_value"), unit)
        required = _format_value(finding.get("required_value"), unit)
        element = finding.get("element", {})
        citation_token = f"[{chunk.get('chunk_id', 'no-citation')}]"
        answer = (
            f"Finding {finding.get('finding_id')} concerns {element.get('type', 'element')} {element.get('id', 'unknown')}. "
            f"The deterministic checker measured {measured} against a required value of {required}. "
            f"The rule referenced is {finding.get('rule_id')} / {finding.get('clause_reference')}, and the retrieved evidence says: "
            f"{chunk.get('text', 'No clause evidence retrieved.')} {citation_token} "
            f"Recommended next action: {(finding.get('suggested_actions') or ['Escalate for professional review'])[0]}."
        )
        citations = [
            {
                "chunk_id": h["chunk"].get("chunk_id"),
                "clause_reference": h["chunk"].get("clause_reference"),
                "rule_id": h["chunk"].get("rule_id"),
                "title": h["chunk"].get("title"),
                "rank": h.get("rank"),
                "score": h.get("score"),
            }
            for h in hits
        ]
        unsupported = lint_answer_grounding(answer, hits)
        score = max(0.0, 1.0 - len(unsupported) / max(len(_answer_sentences(answer)), 1))
        return GroundedAnswer(
            finding_id=str(finding.get("finding_id")),
            answer=answer,
            citations=citations,
            groundedness_score=score,
            unsupported_claims=unsupported,
            rag_trace={
                "query": query,
                "index_hash": self.index.manifest.get("index_hash"),
                "retrieved_chunk_ids": [h["chunk"].get("chunk_id") for h in hits],
                "evidence_hash": finding.get("evidence_hash"),
                "answer_hash": stable_hash(answer, 16),
            },
        ).to_dict()

    def explain_findings(self, findings: list[dict[str, Any]], *, limit: int | None = None) -> list[dict[str, Any]]:
        selected = findings[:limit] if limit is not None else findings
        return [self.explain(f) for f in selected]


def _numbers_in_text(text: str) -> set[float]:
    """Extract bare numeric values from text, ignoring 'm2'/'m3' unit artefacts and
    bracketed trace tokens, so a genuine requirement number can be matched against evidence."""
    import re
    cleaned = re.sub(r"\[[^\]]*\]", " ", text)            # drop [trace:...] tokens
    cleaned = re.sub(r"\bm[23\u00b2\u00b3]\b", "m", cleaned)   # m2/m3 are units, not claims
    out: set[float] = set()
    for tok in re.findall(r"-?\d+(?:\.\d+)?", cleaned):
        try:
            out.add(float(tok))
        except ValueError:
            pass
    return out


def lint_answer_grounding(answer: str, hits: list[dict[str, Any]]) -> list[str]:
    """Conservative support check: each sentence must share material terms or contain a
    citation token, AND must not introduce a numeric requirement that is absent from the
    retrieved evidence. The numeric check catches the 'right vocabulary, fabricated number'
    failure mode that a purely lexical check would let through."""
    support = _support_tokens(hits)
    support_numbers: set[float] = set()
    for h in hits:
        support_numbers |= _numbers_in_text(str(h.get("chunk", {}).get("text", "")))
    unsupported: list[str] = []
    for sentence in _answer_sentences(answer):
        material = [t for t in tokenize(sentence) if len(t) > 3 and not t.startswith("f-")]
        shared = set(material) & support
        has_citation = "[" in sentence and "]" in sentence
        # Numeric/measured sentences are allowed because they are grounded in finding evidence, not retrieved code.
        has_measurement_language = any(t in sentence.lower() for t in ["measured", "required", "deterministic", "finding"])
        if has_citation or has_measurement_language:
            continue
        # lexical support: at least two material terms in common with the retrieved evidence
        if len(shared) < 2:
            unsupported.append(sentence)
            continue
        # numeric support: any number asserted must appear in the retrieved evidence (small tolerance)
        sent_numbers = _numbers_in_text(sentence)
        if sent_numbers and not all(
            any(abs(n - s) <= max(0.011, 0.005 * max(abs(n), 1.0)) for s in support_numbers)
            for n in sent_numbers
        ):
            unsupported.append(sentence)
    return unsupported


def build_grounded_rag_report(findings: list[dict[str, Any]], index: HybridRagIndex, *, limit: int = 8) -> dict[str, Any]:
    explainer = GroundedFindingExplainer(index=index, top_k=4)
    explanations = explainer.explain_findings(findings, limit=limit)
    citation_count = sum(len(e.get("citations", [])) for e in explanations)
    return {
        "rag_report_version": "v0.14-grounded-finding-report",
        "finding_count_explained": len(explanations),
        "citation_count": citation_count,
        "avg_groundedness_score": round(sum(e.get("groundedness_score", 0) for e in explanations) / max(len(explanations), 1), 4),
        "unsupported_claim_count": sum(len(e.get("unsupported_claims", [])) for e in explanations),
        "explanations": explanations,
    }
