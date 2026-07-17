"""v0.16 multi-corpus and source-change RAG governance.

This module simulates the way CodeTrace would manage multiple licensed/official
rulepacks and detect impact when source text changes.  The demo corpus is small,
but the contracts are the same ones needed for a commercial rulepack platform.
"""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import re
from typing import Any

from .rag_corpus import stable_hash, tokenize

NUMERIC_RE = re.compile(r"(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>m²|m2|m|minutes?|exits?|persons?)?", re.IGNORECASE)


def make_versioned_corpus(chunks: list[dict[str, Any]], *, corpus_id: str, version: str, jurisdiction: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in chunks:
        row = dict(c)
        row["corpus_id"] = corpus_id
        row["corpus_version"] = version
        row["jurisdiction"] = jurisdiction
        row["versioned_chunk_hash"] = stable_hash({"corpus_id": corpus_id, "version": version, "chunk": c}, 20)
        out.append(row)
    return out


def simulate_next_rulepack_version(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create a deterministic synthetic next version with small source changes."""
    revised = deepcopy(chunks)
    for c in revised:
        text = str(c.get("text", ""))
        if c.get("rule_id") == "EG-R003" and "travel" in text.lower():
            c["text"] = text + " Pilot note: if travel distance is within 10% of the limit, route geometry should be manually verified."
        if c.get("rule_id") == "FIRE-R001" and "fire" in text.lower():
            c["text"] = text.replace("metadata", "verified fire-rating metadata")
        if c.get("rule_id") == "ZONE-R001" and "setback" in text.lower():
            c["text"] = text + " Local overlay packs may override frontage-specific setback thresholds."
        c["versioned_chunk_hash"] = stable_hash(c, 20)
    return revised


def diff_corpora(old_chunks: list[dict[str, Any]], new_chunks: list[dict[str, Any]]) -> dict[str, Any]:
    def key(c: dict[str, Any]) -> str:
        return str(c.get("source_id") or c.get("chunk_id") or stable_hash(c, 12)) + "|" + str(c.get("source_type"))
    old = {key(c): c for c in old_chunks}
    new = {key(c): c for c in new_chunks}
    added_keys = sorted(set(new) - set(old))
    removed_keys = sorted(set(old) - set(new))
    changed: list[dict[str, Any]] = []
    for k in sorted(set(old) & set(new)):
        old_text = str(old[k].get("text", ""))
        new_text = str(new[k].get("text", ""))
        if stable_hash(old_text) != stable_hash(new_text):
            changed.append({
                "key": k,
                "rule_id": new[k].get("rule_id") or old[k].get("rule_id"),
                "clause_reference": new[k].get("clause_reference") or old[k].get("clause_reference"),
                "old_hash": stable_hash(old_text, 16),
                "new_hash": stable_hash(new_text, 16),
                "token_delta": len(tokenize(new_text)) - len(tokenize(old_text)),
                "numeric_delta": _numeric_delta(old_text, new_text),
                "change_severity": _change_severity(old_text, new_text),
            })
    return {
        "diff_version": "v0.16-corpus-diff",
        "added_count": len(added_keys),
        "removed_count": len(removed_keys),
        "changed_count": len(changed),
        "added_keys": added_keys,
        "removed_keys": removed_keys,
        "changed_chunks": changed,
        "diff_hash": stable_hash({"added": added_keys, "removed": removed_keys, "changed": changed}, 20),
    }


def _numeric_delta(old_text: str, new_text: str) -> list[dict[str, Any]]:
    old_nums = [(m.group("num"), (m.group("unit") or "")) for m in NUMERIC_RE.finditer(old_text or "")]
    new_nums = [(m.group("num"), (m.group("unit") or "")) for m in NUMERIC_RE.finditer(new_text or "")]
    if old_nums == new_nums:
        return []
    return [{"old_numbers": old_nums, "new_numbers": new_nums}]


def _change_severity(old_text: str, new_text: str) -> str:
    old_nums = _numeric_delta(old_text, new_text)
    lower = new_text.lower()
    if old_nums:
        return "requires_professional_review"
    if any(w in lower for w in ["override", "verified", "manual", "limit"]):
        return "needs_rulepack_revalidation"
    return "minor_text_change"


def build_source_change_impact(diff: dict[str, Any], findings: list[dict[str, Any]]) -> dict[str, Any]:
    changed_rules = {c.get("rule_id") for c in diff.get("changed_chunks", []) if c.get("rule_id")}
    changed_clauses = {c.get("clause_reference") for c in diff.get("changed_chunks", []) if c.get("clause_reference")}
    impacted: list[dict[str, Any]] = []
    for f in findings:
        if f.get("rule_id") in changed_rules or f.get("clause_reference") in changed_clauses:
            impacted.append({
                "finding_id": f.get("finding_id"),
                "rule_id": f.get("rule_id"),
                "clause_reference": f.get("clause_reference"),
                "priority": f.get("priority"),
                "risk_score": f.get("risk_score"),
                "required_action": "rerun_review_and_revalidate_explanation",
            })
    return {
        "impact_version": "v0.16-source-change-impact",
        "changed_rule_count": len(changed_rules),
        "changed_clause_count": len(changed_clauses),
        "impacted_finding_count": len(impacted),
        "impacted_findings": impacted,
        "impact_hash": stable_hash(impacted, 20),
    }


def build_overlay_conflict_report(corpora: list[list[dict[str, Any]]]) -> dict[str, Any]:
    by_rule: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for corpus in corpora:
        for c in corpus:
            rule = c.get("rule_id")
            if rule:
                by_rule[str(rule)].append(c)
    conflicts: list[dict[str, Any]] = []
    for rule, chunks in by_rule.items():
        refs = sorted({str(c.get("clause_reference")) for c in chunks if c.get("clause_reference")})
        jurisdictions = sorted({str(c.get("jurisdiction")) for c in chunks if c.get("jurisdiction")})
        text_hashes = sorted({stable_hash(c.get("text", ""), 12) for c in chunks})
        if len(text_hashes) > 1 and len(jurisdictions) > 1:
            conflicts.append({
                "rule_id": rule,
                "jurisdictions": jurisdictions,
                "clause_references": refs,
                "text_variant_count": len(text_hashes),
                "resolution_policy": "jurisdiction_specific_overlay_requires_explicit_project_selection",
            })
    return {
        "overlay_report_version": "v0.16-overlay-conflict-report",
        "rule_count": len(by_rule),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "overlay_status": "explicit_overlay_selection_required" if conflicts else "no_cross_overlay_conflicts_detected",
        "report_hash": stable_hash(conflicts, 20),
    }
