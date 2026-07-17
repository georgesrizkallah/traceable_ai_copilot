"""Incremental, content-addressed review — the efficiency layer.

A reviewer iterating on a design changes one room and re-runs; recomputing every
check over the whole model each time is wasteful. This engine makes review
incremental and memoised:

* every entity (room, door, member) and every rule is content-hashed;
* a finding is cached under the key (entity_hash, rule_fingerprint), so an
  unchanged entity checked by an unchanged rule is never recomputed;
* a design diff identifies exactly which entities were added, removed or modified,
  and only those are re-evaluated.

On a typical single-entity edit this turns an O(entities x rules) pass into an
O(changed x rules) one. The cache is content-addressed, so it is correct under
concurrency and reproducible: identical inputs always hit the same entry.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

from .rules_dsl import CompiledRule, _SCOPE_KEY, _to_finding, _truthy, evaluate


def _stable_hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def entity_hashes(design: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Per-scope map of entity-id -> content hash, plus a project hash."""
    out: dict[str, dict[str, str]] = {"project": {"_": _stable_hash(design.get("project", {}))}}
    for scope, key in _SCOPE_KEY.items():
        out[scope] = {e.get("id", f"#{i}"): _stable_hash(e)
                      for i, e in enumerate(design.get(key, []))}
    return out


@dataclass
class DesignDiff:
    added: dict[str, list[str]] = field(default_factory=dict)
    removed: dict[str, list[str]] = field(default_factory=dict)
    modified: dict[str, list[str]] = field(default_factory=dict)
    unchanged: dict[str, list[str]] = field(default_factory=dict)

    def total_changed(self) -> int:
        return sum(len(v) for v in self.added.values()) + \
               sum(len(v) for v in self.removed.values()) + \
               sum(len(v) for v in self.modified.values())

    def as_dict(self) -> dict[str, Any]:
        return {"added": self.added, "removed": self.removed,
                "modified": self.modified, "changed_count": self.total_changed()}


def diff_designs(old: dict[str, Any], new: dict[str, Any]) -> DesignDiff:
    ho, hn = entity_hashes(old), entity_hashes(new)
    d = DesignDiff()
    for scope in set(ho) | set(hn):
        o = ho.get(scope, {}); n = hn.get(scope, {})
        added = [k for k in n if k not in o]
        removed = [k for k in o if k not in n]
        modified = [k for k in n if k in o and n[k] != o[k]]
        unchanged = [k for k in n if k in o and n[k] == o[k]]
        if added:
            d.added[scope] = added
        if removed:
            d.removed[scope] = removed
        if modified:
            d.modified[scope] = modified
        if unchanged:
            d.unchanged[scope] = unchanged
    return d


class IncrementalReviewer:
    """Memoised reviewer over DSL rules, keyed on (entity_hash, rule_fingerprint)."""

    def __init__(self, rules: list[CompiledRule]):
        self.rules = rules
        self.cache: dict[tuple[str, str], dict[str, Any] | None] = {}
        self.stats = {"hits": 0, "misses": 0}

    def _eval_entity(self, rule: CompiledRule, eid, entity, project, idx) -> dict[str, Any] | None:
        ctx = {rule.scope: entity, "project": project}
        if rule.applies is not None and not _truthy(evaluate(rule.applies, ctx)):
            return None
        ok = evaluate(rule.require, ctx)
        if ok is None:
            return None
        status = "pass" if _truthy(ok) else rule.severity
        return _to_finding(rule, eid, status, ctx, idx)

    def review(self, design: dict[str, Any]) -> list[dict[str, Any]]:
        project = design.get("project", {})
        ehash = entity_hashes(design)
        findings: list[dict[str, Any]] = []
        idx = 1
        for rule in self.rules:
            scope = rule.scope
            if scope == "project":
                entities = [(None, project, ehash["project"]["_"])]
            else:
                entities = [(e.get("id"), e, ehash.get(scope, {}).get(e.get("id", "")))
                            for e in design.get(_SCOPE_KEY.get(scope, ""), [])]
            for eid, entity, h in entities:
                key = (h or _stable_hash(entity), rule.fingerprint())
                if key in self.cache:
                    self.stats["hits"] += 1
                    cached = self.cache[key]
                else:
                    self.stats["misses"] += 1
                    cached = self._eval_entity(rule, eid, entity, project, idx)
                    self.cache[key] = cached
                if cached is not None:
                    # refresh the per-run finding id without recomputing the verdict
                    f = dict(cached); f["finding_id"] = f"DSL-{idx:03d}"
                    findings.append(f); idx += 1
        return findings

    def hit_rate(self) -> float:
        total = self.stats["hits"] + self.stats["misses"]
        return round(self.stats["hits"] / total, 3) if total else 0.0


def benchmark_incremental(design: dict[str, Any], rules: list[CompiledRule],
                          edit: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compare a cold full review with a warm incremental re-review after a single edit."""
    reviewer = IncrementalReviewer(rules)
    t0 = time.perf_counter()
    reviewer.review(design)                       # cold pass populates the cache
    cold = time.perf_counter() - t0
    cold_misses = reviewer.stats["misses"]

    # apply a minimal edit (default: bump the first room's area)
    new = json.loads(json.dumps(design))
    if edit is None and new.get("rooms"):
        new["rooms"][0]["area_m2"] = new["rooms"][0].get("area_m2", 10) + 0.01
    elif edit:
        new.update(edit)

    reviewer.stats = {"hits": 0, "misses": 0}
    t1 = time.perf_counter()
    reviewer.review(new)                          # warm pass reuses unchanged entities
    warm = time.perf_counter() - t1

    diff = diff_designs(design, new)
    speedup = round(cold / warm, 1) if warm > 0 else None
    return {
        "cold_pass_seconds": round(cold, 6), "warm_pass_seconds": round(warm, 6),
        "speedup_x": speedup, "cache_hit_rate_on_edit": reviewer.hit_rate(),
        "entities_recomputed_on_edit": reviewer.stats["misses"],
        "cold_evaluations": cold_misses, "design_diff": diff.as_dict(),
    }
