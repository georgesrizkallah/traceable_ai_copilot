"""v0.11 content-addressed review cache planning."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def stable_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def build_review_cache_index(results: dict[str, Any]) -> dict[str, Any]:
    entries = []
    for case_name, result in sorted((k, v) for k, v in results.items() if not str(k).startswith("_")):
        manifest = result.get("review_manifest", {})
        summary = result.get("summary", {})
        finding_hashes = [f.get("evidence_hash") for f in result.get("findings", []) if f.get("evidence_hash")]
        design_hash = manifest.get("design_hash") or manifest.get("input_hashes", {}).get("design_sha256")
        rulepack_hash = manifest.get("rulepack_hash") or manifest.get("input_hashes", {}).get("rules_sha256")
        cache_key = stable_hash({
            "case": case_name,
            "design_hash": design_hash,
            "rulepack_hash": rulepack_hash,
            "finding_hashes": finding_hashes,
        })
        entries.append({
            "case_name": case_name,
            "cache_key": cache_key,
            "design_hash": design_hash,
            "rulepack_hash": rulepack_hash,
            "finding_hash_count": len(finding_hashes),
            "total_risk_score": summary.get("total_risk_score", 0),
            "cacheable": bool(design_hash and rulepack_hash),
        })
    reusable = [e for e in entries if e["cacheable"]]
    return {
        "cache_version": "v0.11-content-addressed-review-cache",
        "entry_count": len(entries),
        "reusable_entry_count": len(reusable),
        "reuse_eligibility_rate": round(len(reusable) / len(entries), 3) if entries else 1.0,
        "cache_key_strategy": "sha256(case_name + design_hash + rulepack_hash + finding_hashes)",
        "invalidates_on": ["design_hash_change", "rulepack_hash_change", "finding_contract_change", "clause_bank_hash_change"],
        "entries": entries,
    }


def compare_cache_indices(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    before_map = {e["case_name"]: e["cache_key"] for e in before.get("entries", [])}
    after_map = {e["case_name"]: e["cache_key"] for e in after.get("entries", [])}
    unchanged = [name for name, key in after_map.items() if before_map.get(name) == key]
    changed = [name for name, key in after_map.items() if before_map.get(name) not in {None, key}]
    added = [name for name in after_map if name not in before_map]
    return {
        "unchanged": sorted(unchanged),
        "changed": sorted(changed),
        "added": sorted(added),
        "reuse_rate": round(len(unchanged) / len(after_map), 3) if after_map else 1.0,
    }
