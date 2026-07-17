"""Incremental review planner for BIM/design revisions.

A real design-review product should avoid recomputing everything when only one
room or door changes. This module fingerprints individual elements and produces
a deterministic invalidation plan.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def stable_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def element_fingerprints(design: dict[str, Any]) -> dict[str, str]:
    fingerprints: dict[str, str] = {"project": stable_hash(design.get("project", {}))}
    for section, prefix in [("rooms", "room"), ("doors", "door"), ("corridors", "corridor"), ("exits", "exit")]:
        for item in design.get(section, []) or []:
            item_id = str(item.get("id", "unknown"))
            fingerprints[f"{prefix}:{item_id}"] = stable_hash(item)
    adjacency = design.get("adjacency", []) or []
    for i, edge in enumerate(adjacency, start=1):
        edge_id = f"{edge.get('from','?')}->{edge.get('to','?')}:{i}"
        fingerprints[f"edge:{edge_id}"] = stable_hash(edge)
    return fingerprints


def build_incremental_review_plan(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    before_fp = element_fingerprints(before)
    after_fp = element_fingerprints(after)
    before_keys = set(before_fp)
    after_keys = set(after_fp)
    added = sorted(after_keys - before_keys)
    removed = sorted(before_keys - after_keys)
    changed = sorted(k for k in before_keys & after_keys if before_fp[k] != after_fp[k])
    unchanged = sorted(k for k in before_keys & after_keys if before_fp[k] == after_fp[k])
    invalidated_sections = sorted({k.split(":", 1)[0] for k in added + removed + changed})
    impacted_check_families = _impacted_checks(invalidated_sections)
    reuse_ratio = round(len(unchanged) / max(1, len(after_keys | before_keys)), 3)
    return {
        "planner_version": "v0.10-incremental-review-cache-plan",
        "before_element_count": len(before_fp),
        "after_element_count": len(after_fp),
        "added_elements": added,
        "removed_elements": removed,
        "changed_elements": changed,
        "unchanged_element_count": len(unchanged),
        "cache_reuse_ratio": reuse_ratio,
        "invalidated_sections": invalidated_sections,
        "impacted_check_families": impacted_check_families,
        "recommendation": "run_targeted_review" if reuse_ratio >= 0.65 else "run_full_review",
    }


def _impacted_checks(sections: list[str]) -> list[str]:
    mapping = {
        "project": ["metadata", "exit_separation", "setback_context"],
        "room": ["room_dimensions", "occupancy", "egress_origin", "fire_metadata"],
        "door": ["door_width", "accessibility", "egress_capacity", "connectivity"],
        "corridor": ["corridor_width", "dead_end_corridor", "egress_graph"],
        "exit": ["exit_count", "egress_capacity", "egress_graph"],
        "edge": ["travel_distance", "egress_graph", "redundancy"],
    }
    impacted: set[str] = set()
    for section in sections:
        impacted.update(mapping.get(section, []))
    return sorted(impacted)
