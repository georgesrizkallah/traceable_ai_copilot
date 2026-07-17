"""Benchmark evaluation utilities."""

from __future__ import annotations

from typing import Any


def evaluate_expected_findings(results_by_case: dict[str, dict[str, Any]], expected: dict[str, Any]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    total_expected = 0
    total_hit = 0
    total_extra = 0
    for case_name, expectation in expected.items():
        expected_types = set(expectation.get("expected_check_types", []))
        result = results_by_case.get(case_name, {})
        actual_types = {f.get("check_type") for f in result.get("findings", [])}
        hit = expected_types & actual_types
        missed = expected_types - actual_types
        extra = actual_types - expected_types
        total_expected += len(expected_types)
        total_hit += len(hit)
        total_extra += len(extra)
        rows.append({
            "case": case_name,
            "expected": sorted(expected_types),
            "actual": sorted(t for t in actual_types if t),
            "hit": sorted(hit),
            "missed": sorted(missed),
            "extra": sorted(extra),
            "passed": not missed,
        })
    recall = round(total_hit / total_expected, 3) if total_expected else 1.0
    precision = round(total_hit / (total_hit + total_extra), 3) if (total_hit + total_extra) else 1.0
    return {
        "case_count": len(expected),
        "rule_recall": recall,
        "rule_precision": precision,
        "rows": rows,
    }
