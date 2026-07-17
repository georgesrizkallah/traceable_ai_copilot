"""Tamper-evident review-package metadata.

This is not a legal digital-signature system. It creates deterministic hashes for
inputs, rule packs, and findings so a pilot user can prove which model/rule
snapshot produced a given report. In a production SaaS this layer would be
backed by database immutability, tenant isolation, and optional external signing.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_payload(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


def _stable_findings_payload(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stable: list[dict[str, Any]] = []
    for finding in findings:
        item = json.loads(canonical_json(finding))
        # Runtime timestamps should not change the identity of an otherwise
        # identical review. The manifest still records generated_at separately.
        if isinstance(item.get("trace"), dict):
            item["trace"].pop("generated_at", None)
        stable.append(item)
    return stable


def build_review_manifest(
    *,
    design: dict[str, Any],
    rules: list[dict[str, Any]],
    clauses: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    engine_version: str = "0.3.0-scaleup",
) -> dict[str, Any]:
    design_hash = sha256_payload(design)
    rules_hash = sha256_payload(rules)
    clauses_hash = sha256_payload(clauses)
    findings_hash = sha256_payload(_stable_findings_payload(findings))
    review_id = hashlib.sha256(f"{design_hash}:{rules_hash}:{findings_hash}".encode("utf-8")).hexdigest()[:16]
    return {
        "review_id": f"CTR-{review_id.upper()}",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "engine_version": engine_version,
        "input_hashes": {
            "design_sha256": design_hash,
            "rules_sha256": rules_hash,
            "clauses_sha256": clauses_hash,
            "findings_sha256": findings_hash,
        },
        "traceability_note": "Hashes allow reviewers to confirm that the report matches the design/rule/clause snapshot used during review.",
    }
