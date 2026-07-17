"""v0.14 RAG corpus builder for CodeTrace AI.

This module converts the demo rulepack and clause bank into small, citable
chunks that can be indexed without external services. The point is not to
pretend this is a legal code corpus; the point is to demonstrate a traceable
RAG architecture that can later be pointed at licensed/official code text.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re
from typing import Any, Iterable

TOKEN_RE = re.compile(r"[A-Za-z0-9_.-]+")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def stable_hash(payload: Any, length: int = 16) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:length]


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text or "")]


def sentence_split(text: str) -> list[str]:
    pieces = [p.strip() for p in SENTENCE_RE.split(text or "") if p.strip()]
    return pieces or ([text.strip()] if text and text.strip() else [])


@dataclass(frozen=True)
class RagChunk:
    chunk_id: str
    source_id: str
    source_type: str
    rule_id: str | None
    clause_reference: str | None
    title: str
    text: str
    token_count: int
    source_note: str | None = None
    jurisdiction: str | None = None
    code_profile: str | None = None
    section_path: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RagCorpusBuilder:
    """Create deterministic, source-attributed chunks from rules and clauses."""

    def __init__(self, *, max_tokens: int = 90, overlap_sentences: int = 1):
        self.max_tokens = max_tokens
        self.overlap_sentences = max(0, overlap_sentences)

    def build(self, rules: list[dict[str, Any]], clauses: list[dict[str, Any]]) -> list[dict[str, Any]]:
        chunks: list[RagChunk] = []
        chunks.extend(self._clause_chunks(clauses))
        chunks.extend(self._rule_chunks(rules))
        chunks.extend(self._rule_clause_bridge_chunks(rules, clauses))
        return [c.to_dict() for c in chunks]

    def _pack_sentences(self, sentences: list[str]) -> list[str]:
        if not sentences:
            return []
        packs: list[list[str]] = []
        current: list[str] = []
        count = 0
        for sentence in sentences:
            sentence_count = len(tokenize(sentence))
            if current and count + sentence_count > self.max_tokens:
                packs.append(current)
                current = current[-self.overlap_sentences :] if self.overlap_sentences else []
                count = sum(len(tokenize(s)) for s in current)
            current.append(sentence)
            count += sentence_count
        if current:
            packs.append(current)
        return [" ".join(p) for p in packs]

    def _clause_chunks(self, clauses: list[dict[str, Any]]) -> Iterable[RagChunk]:
        for clause in clauses:
            ref = clause.get("clause_reference")
            title = clause.get("title") or ref or "Untitled clause"
            text = str(clause.get("text", ""))
            sentences = sentence_split(text)
            for idx, packed in enumerate(self._pack_sentences(sentences) or [text]):
                payload = {
                    "type": "clause",
                    "ref": ref,
                    "idx": idx,
                    "title": title,
                    "text": packed,
                }
                yield RagChunk(
                    chunk_id=f"clause:{ref}:{idx}:{stable_hash(payload, 8)}",
                    source_id=str(ref or clause.get("rule_id") or stable_hash(clause, 8)),
                    source_type="clause",
                    rule_id=clause.get("rule_id"),
                    clause_reference=ref,
                    title=str(title),
                    text=packed,
                    token_count=len(tokenize(packed)),
                    source_note=clause.get("source_note"),
                    jurisdiction="demo-not-legal",
                    code_profile="DEMO_AEC_STARTUP_PROFILE_V2",
                    section_path=[str(ref)] if ref else [],
                )

    def _rule_chunks(self, rules: list[dict[str, Any]]) -> Iterable[RagChunk]:
        for rule in rules:
            text_parts = [
                f"Rule {rule.get('rule_id')}: {rule.get('name')}",
                f"Check type: {rule.get('check_type')}",
                f"Rationale: {rule.get('rationale')}",
                f"Clause reference: {rule.get('clause_reference')}",
                f"Threshold: {rule.get('threshold')}",
                f"Unit: {rule.get('unit')}",
                f"Suggested actions: {'; '.join(rule.get('suggested_actions', []))}",
            ]
            text = ". ".join(str(p) for p in text_parts if p and not str(p).endswith("None"))
            payload = {"type": "rule", "rule_id": rule.get("rule_id"), "text": text}
            yield RagChunk(
                chunk_id=f"rule:{rule.get('rule_id')}:{stable_hash(payload, 8)}",
                source_id=str(rule.get("rule_id")),
                source_type="rule",
                rule_id=rule.get("rule_id"),
                clause_reference=rule.get("clause_reference"),
                title=str(rule.get("name", rule.get("rule_id"))),
                text=text,
                token_count=len(tokenize(text)),
                source_note="Compiled from demo rulepack metadata; not legal code.",
                jurisdiction="demo-not-legal",
                code_profile="DEMO_AEC_STARTUP_PROFILE_V2",
                section_path=[str(rule.get("clause_reference"))] if rule.get("clause_reference") else [],
            )

    def _rule_clause_bridge_chunks(self, rules: list[dict[str, Any]], clauses: list[dict[str, Any]]) -> Iterable[RagChunk]:
        by_ref = {c.get("clause_reference"): c for c in clauses}
        for rule in rules:
            clause = by_ref.get(rule.get("clause_reference"), {})
            text = (
                f"Trace bridge for {rule.get('rule_id')} / {rule.get('name')}. "
                f"The deterministic check type is {rule.get('check_type')}. "
                f"The applicable evidence is measured_value, required_value, element, and evidence_hash from the finding. "
                f"The cited clause is {rule.get('clause_reference')}: {clause.get('title', '')}. "
                f"Clause summary: {clause.get('text', rule.get('rationale', ''))}"
            )
            payload = {"type": "bridge", "rule_id": rule.get("rule_id"), "text": text}
            yield RagChunk(
                chunk_id=f"bridge:{rule.get('rule_id')}:{stable_hash(payload, 8)}",
                source_id=str(rule.get("rule_id")),
                source_type="trace_bridge",
                rule_id=rule.get("rule_id"),
                clause_reference=rule.get("clause_reference"),
                title=f"Trace bridge — {rule.get('name')}",
                text=text,
                token_count=len(tokenize(text)),
                source_note="RAG bridge chunk linking deterministic finding evidence to source clause.",
                jurisdiction="demo-not-legal",
                code_profile="DEMO_AEC_STARTUP_PROFILE_V2",
                section_path=[str(rule.get("clause_reference"))] if rule.get("clause_reference") else [],
            )


def build_rag_corpus(rules: list[dict[str, Any]], clauses: list[dict[str, Any]], *, max_tokens: int = 90) -> list[dict[str, Any]]:
    return RagCorpusBuilder(max_tokens=max_tokens).build(rules, clauses)
