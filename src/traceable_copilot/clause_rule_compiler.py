"""v0.16 clause-to-rule candidate compiler.

This is not an autonomous legal-code compiler.  It drafts candidate structured
rules from citable chunks and marks every candidate as requiring professional
human review before activation.
"""

from __future__ import annotations

import re
from typing import Any

from .rag_corpus import stable_hash, tokenize

THRESHOLD_RE = re.compile(r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>m²|m2|m|minutes?|exits?|persons?)", re.IGNORECASE)

CHECK_TYPE_HINTS = [
    ("egress_travel_distance", ["travel", "distance", "egress", "path"]),
    ("minimum_width", ["width", "door", "corridor", "opening"]),
    ("exit_count", ["exit", "exits", "occupant", "load"]),
    ("fire_rating_metadata", ["fire", "rating", "metadata"]),
    ("setback", ["setback", "zoning", "frontage", "property"]),
    ("layout_connectivity", ["door", "connected", "inaccessible", "room"]),
    ("data_quality", ["missing", "metadata", "profile", "required"]),
]


def compile_rule_candidates(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for chunk in chunks:
        if chunk.get("source_type") not in {"clause", "trace_bridge"}:
            continue
        rule_id = chunk.get("rule_id")
        clause_reference = chunk.get("clause_reference")
        text = str(chunk.get("text", ""))
        if not rule_id or not clause_reference or rule_id in seen:
            continue
        seen.add(str(rule_id))
        thresholds = [m.groupdict() for m in THRESHOLD_RE.finditer(text)]
        check_type, confidence = infer_check_type(text)
        candidate = {
            "candidate_id": f"CAND-{stable_hash({'rule': rule_id, 'clause': clause_reference}, 10)}",
            "source_chunk_id": chunk.get("chunk_id"),
            "rule_id": rule_id,
            "clause_reference": clause_reference,
            "inferred_check_type": check_type,
            "inference_confidence": confidence,
            "threshold_candidates": thresholds,
            "activation_status": "draft_requires_professional_review",
            "compiler_warnings": _warnings(text, thresholds, confidence),
            "draft_policy_object": {
                "rule_id": rule_id,
                "check_type": check_type,
                "clause_reference": clause_reference,
                "threshold": thresholds[0]["value"] if thresholds else None,
                "unit": thresholds[0].get("unit") if thresholds else None,
                "human_approval_required": True,
            },
            "source_hash": stable_hash(text, 16),
        }
        candidates.append(candidate)
    return {
        "compiler_version": "v0.16-clause-to-rule-candidate-compiler",
        "candidate_count": len(candidates),
        "activation_policy": "No compiled candidate may be used for compliance decisions until approved by a qualified human reviewer.",
        "candidates": candidates,
        "compiler_hash": stable_hash(candidates, 20),
    }


def infer_check_type(text: str) -> tuple[str, float]:
    toks = set(tokenize(text))
    best = ("manual_review", 0)
    for check_type, words in CHECK_TYPE_HINTS:
        score = len(toks & set(words))
        if score > best[1]:
            best = (check_type, score)
    confidence = min(best[1] / 4, 1.0)
    return best[0], round(confidence, 4)


def _warnings(text: str, thresholds: list[dict[str, Any]], confidence: float) -> list[str]:
    warnings: list[str] = []
    if not thresholds:
        warnings.append("no_numeric_threshold_detected")
    if confidence < 0.5:
        warnings.append("low_check_type_confidence")
    if any(word in text.lower() for word in ["exception", "unless", "where permitted", "local overlay"]):
        warnings.append("possible_exception_or_overlay_language")
    return warnings
