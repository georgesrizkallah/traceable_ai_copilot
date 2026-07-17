"""LLM-backed grounded explanation backend (optional, safety-gated).

The deterministic ``GroundedFindingExplainer`` in ``rag_grounding`` answers
findings using a fixed template. This module adds the *generative* half of
"retrieval-augmented generation" while preserving the project's core safety
property: **the rule engine decides; the LLM only narrates retrieved evidence.**

Design contract
---------------
1. Retrieval is unchanged: the same ``HybridRagIndex`` selects clause chunks.
2. The model is prompted with ONLY the finding's deterministic facts and the
   retrieved chunk text, and is instructed to add no normative requirement that
   is not present in those chunks.
3. Every generated answer is passed through the *same* ``lint_answer_grounding``
   guardrail used elsewhere. If the model's output contains ungrounded
   sentences beyond a small tolerance, the backend **rejects the generation and
   falls back to the deterministic explainer** rather than surfacing unverified
   text. This makes the LLM strictly additive: it can improve readability but
   can never reduce traceability.
4. If no API key is configured, the backend transparently uses the
   deterministic explainer. Tests therefore run offline and are repeatable.

The output schema matches ``GroundedFindingExplainer.explain`` exactly, so this
is a drop-in backend selectable via ``backend="llm"``.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from .rag_corpus import stable_hash
from .rag_grounding import (
    GroundedFindingExplainer,
    _answer_sentences,
    build_finding_query,
    lint_answer_grounding,
)
from .rag_index import HybridRagIndex

_ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
_DEFAULT_MODEL = "claude-sonnet-4-6"

_SYSTEM_PROMPT = (
    "You are a building-code compliance explainer embedded in a traceable AEC "
    "design-review tool. A deterministic rule engine has ALREADY decided the "
    "finding; you do not re-decide it. Write a 2-4 sentence plain-language "
    "explanation for a designer. Strict rules:\n"
    "1. State only requirements that appear verbatim in the RETRIEVED CLAUSE "
    "EVIDENCE provided. Never introduce a numeric threshold, code section, or "
    "obligation that is not in that evidence or in the deterministic finding.\n"
    "2. Cite the clause by inserting its bracketed chunk id, e.g. [clause::EG-R001::0], "
    "in the sentence that relies on it.\n"
    "3. End with the single recommended next action from the finding.\n"
    "4. Include the disclaimer that this is a prototype demo profile, not a legal "
    "compliance determination.\n"
    "Do not output anything except the explanation paragraph."
)


class LlmConfig:
    """Resolved configuration for the optional LLM call."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = _DEFAULT_MODEL,
        max_tokens: int = 400,
        timeout_s: float = 30.0,
        unsupported_tolerance: int = 1,
    ) -> None:
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.model = model
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.unsupported_tolerance = unsupported_tolerance

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)


def _build_evidence_block(hits: list[dict[str, Any]]) -> str:
    lines = []
    for h in hits:
        chunk = h.get("chunk", {})
        lines.append(
            f"[{chunk.get('chunk_id')}] ({chunk.get('clause_reference') or chunk.get('rule_id')}) "
            f"{chunk.get('title')}: {chunk.get('text')}"
        )
    return "\n".join(lines) if lines else "(no clause evidence retrieved)"


def _build_user_prompt(finding: dict[str, Any], hits: list[dict[str, Any]]) -> str:
    unit = finding.get("unit") or ""
    action = (finding.get("suggested_actions") or ["Escalate for professional review"])[0]
    return (
        "DETERMINISTIC FINDING (already decided, do not change):\n"
        f"- finding_id: {finding.get('finding_id')}\n"
        f"- rule: {finding.get('rule_id')} / {finding.get('rule_name')}\n"
        f"- clause_reference: {finding.get('clause_reference')}\n"
        f"- element: {finding.get('element', {}).get('type')} {finding.get('element', {}).get('id')}\n"
        f"- measured_value: {finding.get('measured_value')} {unit}\n"
        f"- required_value: {finding.get('required_value')} {unit}\n"
        f"- status: {finding.get('status')}\n"
        f"- recommended_next_action: {action}\n\n"
        "RETRIEVED CLAUSE EVIDENCE (the ONLY source of normative requirements):\n"
        f"{_build_evidence_block(hits)}\n"
    )


def _call_anthropic(config: LlmConfig, system: str, user: str) -> str:
    """Single stdlib HTTP call to the Anthropic Messages API. Returns text or raises."""
    payload = json.dumps(
        {
            "model": config.model,
            "max_tokens": config.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        _ANTHROPIC_URL,
        data=payload,
        headers={
            "content-type": "application/json",
            "x-api-key": config.api_key or "",
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=config.timeout_s) as response:
        body = json.loads(response.read().decode("utf-8"))
    blocks = body.get("content", [])
    text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
    if not text:
        raise RuntimeError("Anthropic API returned no text content.")
    return text


class LlmGroundedFindingExplainer:
    """RAG explainer with an LLM generation step, gated by the grounding guardrail."""

    def __init__(
        self,
        index: HybridRagIndex,
        *,
        top_k: int = 4,
        config: LlmConfig | None = None,
    ) -> None:
        self.index = index
        self.top_k = top_k
        self.config = config or LlmConfig()
        self._fallback = GroundedFindingExplainer(index=index, top_k=top_k)

    def explain(self, finding: dict[str, Any]) -> dict[str, Any]:
        # If no key, behave exactly like the deterministic explainer but label the backend.
        if not self.config.enabled:
            result = self._fallback.explain(finding)
            result["generation_backend"] = "deterministic_template"
            result["llm_status"] = "disabled_no_api_key"
            return result

        query = build_finding_query(finding)
        hits = self.index.search(query, top_k=self.top_k)
        try:
            answer = _call_anthropic(
                self.config, _SYSTEM_PROMPT, _build_user_prompt(finding, hits)
            )
        except (urllib.error.URLError, RuntimeError, ValueError, TimeoutError) as exc:
            result = self._fallback.explain(finding)
            result["generation_backend"] = "deterministic_template"
            result["llm_status"] = f"fallback_after_error: {type(exc).__name__}"
            return result

        unsupported = lint_answer_grounding(answer, hits)
        # Safety gate: if the model over-claimed, reject its text and fall back.
        if len(unsupported) > self.config.unsupported_tolerance:
            result = self._fallback.explain(finding)
            result["generation_backend"] = "deterministic_template"
            result["llm_status"] = "rejected_failed_grounding_gate"
            result["rejected_llm_unsupported_claims"] = unsupported
            return result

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
        score = max(0.0, 1.0 - len(unsupported) / max(len(_answer_sentences(answer)), 1))
        return {
            "finding_id": str(finding.get("finding_id")),
            "answer": answer,
            "citations": citations,
            "groundedness_score": round(score, 4),
            "unsupported_claims": unsupported,
            "generation_backend": "llm",
            "llm_status": "accepted",
            "llm_model": self.config.model,
            "rag_trace": {
                "query": query,
                "index_hash": self.index.manifest.get("index_hash"),
                "retrieved_chunk_ids": [h["chunk"].get("chunk_id") for h in hits],
                "evidence_hash": finding.get("evidence_hash"),
                "answer_hash": stable_hash(answer, 16),
            },
        }

    def explain_findings(
        self, findings: list[dict[str, Any]], *, limit: int | None = None
    ) -> list[dict[str, Any]]:
        selected = findings[:limit] if limit is not None else findings
        return [self.explain(f) for f in selected]


def select_explainer(
    index: HybridRagIndex,
    *,
    backend: str = "auto",
    top_k: int = 4,
    config: LlmConfig | None = None,
) -> Any:
    """Factory: ``deterministic`` | ``llm`` | ``auto`` (llm when a key exists, else deterministic)."""
    cfg = config or LlmConfig()
    if backend == "deterministic":
        return GroundedFindingExplainer(index=index, top_k=top_k)
    if backend == "llm":
        return LlmGroundedFindingExplainer(index=index, top_k=top_k, config=cfg)
    if backend == "auto":
        if cfg.enabled:
            return LlmGroundedFindingExplainer(index=index, top_k=top_k, config=cfg)
        return GroundedFindingExplainer(index=index, top_k=top_k)
    raise ValueError(f"Unknown backend '{backend}'. Use 'deterministic', 'llm', or 'auto'.")
