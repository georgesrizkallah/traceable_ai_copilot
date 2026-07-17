"""v0.12 deterministic invariant fuzzer for rule-engine robustness.

This is not a replacement for Hypothesis, but it gives the project dependency-free
property-style checks that can run in simple grading/incubator environments.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from .rule_engine import run_checks, summarize_findings


def perturb_design(design: dict[str, Any], *, seed: int, magnitude: float = 0.08) -> dict[str, Any]:
    rng = random.Random(seed)
    mutated = copy.deepcopy(design)
    for room in mutated.get("rooms", []):
        for key in ("area_m2", "width_m"):
            if isinstance(room.get(key), (int, float)):
                room[key] = round(float(room[key]) * (1 + rng.uniform(-magnitude, magnitude)), 4)
    for door in mutated.get("doors", []):
        if isinstance(door.get("width_m"), (int, float)):
            door["width_m"] = round(float(door["width_m"]) * (1 + rng.uniform(-magnitude, magnitude)), 4)
    for edge in mutated.get("adjacency", []):
        if isinstance(edge.get("distance_m"), (int, float)):
            edge["distance_m"] = round(float(edge["distance_m"]) * (1 + rng.uniform(-magnitude, magnitude)), 4)
    return mutated


def _invariants_hold(findings: list[dict[str, Any]], summary: dict[str, Any]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    ids = [f.get("finding_id") for f in findings]
    if len(ids) != len(set(ids)):
        errors.append("finding_ids_not_unique")
    if any(float(f.get("risk_score", 0) or 0) < 0 for f in findings):
        errors.append("negative_risk_score")
    severity_sum = int(summary.get("fail", 0) or 0) + int(summary.get("warning", 0) or 0) + int(summary.get("info", 0) or 0)
    if severity_sum != len(findings):
        errors.append("summary_severity_count_mismatch")
    if any(not f.get("rule_id") for f in findings):
        errors.append("missing_rule_id")
    return not errors, errors


def run_invariant_fuzzer(base_design: dict[str, Any], rules: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None = None, *, seeds: int = 30) -> dict[str, Any]:
    trials = []
    failure_count = 0
    for seed in range(seeds):
        mutated = perturb_design(base_design, seed=seed)
        findings = run_checks(mutated, rules, occupancy_profile=occupancy_profile)
        summary = summarize_findings(findings)
        ok, errors = _invariants_hold(findings, summary)
        if not ok:
            failure_count += 1
        trials.append({
            "seed": seed,
            "passed": ok,
            "errors": errors,
            "finding_count": len(findings),
            "total_risk_score": summary.get("total_risk_score", 0),
        })
    stability = _priority_stability(trials)
    return {
        "artifact": "deterministic_invariant_fuzzer_v12",
        "trial_count": len(trials),
        "failure_count": failure_count,
        "pass_rate": round((len(trials) - failure_count) / max(1, len(trials)), 3),
        "risk_score_range": {
            "min": min((float(t.get("total_risk_score", 0) or 0) for t in trials), default=0),
            "max": max((float(t.get("total_risk_score", 0) or 0) for t in trials), default=0),
        },
        "stability": stability,
        "sample_trials": trials[:10],
        "status": "invariants_hold" if failure_count == 0 else "invariants_failed",
    }


def _priority_stability(trials: list[dict[str, Any]]) -> dict[str, Any]:
    scores = [float(t.get("total_risk_score", 0) or 0) for t in trials]
    if not scores:
        return {"range": 0, "coefficient": 1.0}
    spread = max(scores) - min(scores)
    avg = sum(scores) / len(scores)
    coefficient = 1.0 if avg == 0 else max(0.0, 1.0 - spread / max(avg, 1.0))
    return {"risk_spread": round(spread, 2), "stability_coefficient": round(coefficient, 3)}
