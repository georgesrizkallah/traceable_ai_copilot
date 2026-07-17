"""Deterministic mutation-testing utilities for the compliance engine."""

from __future__ import annotations

import copy
import random
from typing import Any

from .retrieval import ClauseRetriever
from .rule_engine import run_checks, summarize_findings


def mutate_design(design: dict[str, Any], seed: int, intensity: float = 0.12) -> dict[str, Any]:
    rng = random.Random(seed)
    mutated = copy.deepcopy(design)
    for room in mutated.get("rooms", []) or []:
        if isinstance(room.get("area_m2"), (int, float)):
            room["area_m2"] = round(max(0.0, float(room["area_m2"]) * rng.uniform(1 - intensity, 1 + intensity)), 3)
        if isinstance(room.get("width_m"), (int, float)):
            room["width_m"] = round(max(0.0, float(room["width_m"]) * rng.uniform(1 - intensity, 1 + intensity)), 3)
    for door in mutated.get("doors", []) or []:
        if isinstance(door.get("width_m"), (int, float)):
            door["width_m"] = round(max(0.0, float(door["width_m"]) * rng.uniform(1 - intensity, 1 + intensity)), 3)
    for edge in mutated.get("adjacency", []) or []:
        if isinstance(edge.get("distance_m"), (int, float)):
            edge["distance_m"] = round(max(0.0, float(edge["distance_m"]) * rng.uniform(1 - intensity, 1 + intensity)), 3)
    return mutated


def run_mutation_suite(base_design: dict[str, Any], rules: list[dict[str, Any]], clauses: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None = None, seeds: int = 12) -> dict[str, Any]:
    retriever = ClauseRetriever(clauses)
    baseline_findings = [retriever.attach_clause(f) for f in run_checks(base_design, rules, occupancy_profile=occupancy_profile)]
    baseline_summary = summarize_findings(baseline_findings)
    baseline_risk = float(baseline_summary.get("total_risk_score", 0) or 0)
    mutations = []
    for seed in range(1, seeds + 1):
        mutated = mutate_design(base_design, seed=seed)
        findings = [retriever.attach_clause(f) for f in run_checks(mutated, rules, occupancy_profile=occupancy_profile)]
        summary = summarize_findings(findings)
        risk = float(summary.get("total_risk_score", 0) or 0)
        mutations.append({
            "seed": seed,
            "finding_count": len(findings),
            "total_risk_score": risk,
            "risk_delta_vs_baseline": round(risk - baseline_risk, 3),
            "p1_count": summary.get("by_priority", {}).get("P1", 0),
        })
    deltas = [abs(m["risk_delta_vs_baseline"]) for m in mutations]
    return {
        "suite_version": "v0.10-engine-mutation-suite",
        "baseline": {
            "finding_count": len(baseline_findings),
            "total_risk_score": baseline_risk,
            "p1_count": baseline_summary.get("by_priority", {}).get("P1", 0),
        },
        "mutation_count": len(mutations),
        "max_abs_risk_delta": round(max(deltas) if deltas else 0.0, 3),
        "mean_abs_risk_delta": round(sum(deltas) / max(1, len(deltas)), 3),
        "mutations": mutations,
        "interpretation": "stable_under_small_schematic_perturbations" if (sum(deltas) / max(1, len(deltas))) < max(20.0, baseline_risk * 0.15) else "sensitive_to_small_dimension_changes",
    }
