"""v0.13 full-semester-equivalent workload planner.

This module turns the prototype into an academic/research program with a
credible summer workload. It intentionally avoids unverifiable claims about AUB
credit policy; instead it expresses the project as a deliverables/work-hours
matrix that a supervisor can adjust.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class WorkPackage:
    code: str
    title: str
    weeks: list[int]
    estimated_hours: int
    technical_outputs: list[str]
    evaluation_gate: str


DEFAULT_WORKPACKAGES = [
    WorkPackage("WP1", "Problem framing, code-scope selection, and safety/legal boundary", [1], 14,
                ["rulepack boundary document", "demo/legal disclaimer", "data requirements checklist"],
                "Scope is narrow enough for deterministic checking and clearly not legal advice."),
    WorkPackage("WP2", "Structured design schema, validators, and benchmark-case expansion", [1, 2], 24,
                ["JSON schema", "10+ benchmark cases", "schema validation report"],
                "Every case validates or emits explicit data-quality gaps."),
    WorkPackage("WP3", "Deterministic rule engine and rulepack governance", [2, 3, 4], 34,
                ["rule handlers", "rule static analysis", "rulepack lifecycle plan"],
                "Rules are explainable, versioned, and statically checked for conflicts."),
    WorkPackage("WP4", "Spatial/egress graph intelligence and BIM-style traceability", [4, 5], 28,
                ["egress diagnostics", "spatial kernel", "pseudo-IFC GUID traceability"],
                "Findings trace back to model elements and graph/path evidence."),
    WorkPackage("WP5", "Grounded AI explanation layer and guardrails", [5, 6], 24,
                ["clause retrieval", "explainability linter", "guardrail audit"],
                "No finding is accepted without clause, measured evidence, and hash metadata."),
    WorkPackage("WP6", "Scenario simulation, revision diff, and design-option optimization", [6, 7, 8], 34,
                ["risk twin", "semantic diff", "multi-objective design optimizer"],
                "At least one scenario demonstrates measurable risk reduction without hiding residual risk."),
    WorkPackage("WP7", "Developer platform hardening", [8, 9], 32,
                ["SQLite persistence", "SDK", "contract tests", "golden snapshots", "trace query"],
                "Review artifacts can be stored, retrieved, tested, queried, and regression-checked."),
    WorkPackage("WP8", "Advanced verification and stress testing", [9, 10], 26,
                ["mutation tests", "invariant fuzzer", "boundary analyzer", "performance profile"],
                "The prototype has repeatable evidence of stability under controlled perturbations."),
    WorkPackage("WP9", "Pilot/market/enterprise readiness layer", [10, 11], 24,
                ["ROI model", "procurement readiness", "pilot assurance case", "risk register"],
                "Startup story connects technical evidence to pilot ROI and adoption risk."),
    WorkPackage("WP10", "Final defense package and reproducible release", [12], 24,
                ["final report", "demo script", "release manifest", "defense checklist"],
                "A supervisor/evaluator can rerun tests, inspect outputs, and understand limitations."),
]


def build_semester_workload_plan(*, weeks: int = 12, target_hours: int = 244) -> dict[str, Any]:
    packages = [asdict(p) for p in DEFAULT_WORKPACKAGES]
    total_hours = sum(p["estimated_hours"] for p in packages)
    hours_by_week = {str(i): 0 for i in range(1, weeks + 1)}
    for package in packages:
        share = package["estimated_hours"] / max(len(package["weeks"]), 1)
        for week in package["weeks"]:
            hours_by_week[str(week)] = round(hours_by_week.get(str(week), 0) + share, 1)
    if total_hours < target_hours:
        reserve = target_hours - total_hours
        packages.append({
            "code": "WPX",
            "title": "Supervisor-directed iteration, office-hour corrections, and polish buffer",
            "weeks": list(range(1, weeks + 1)),
            "estimated_hours": reserve,
            "technical_outputs": ["correction log", "refinement commits", "final polish"],
            "evaluation_gate": "Buffer is used for professor feedback, bug fixes, and final presentation refinement.",
        })
        for week in range(1, weeks + 1):
            hours_by_week[str(week)] = round(hours_by_week[str(week)] + reserve / weeks, 1)
        total_hours = target_hours
    deliverables = []
    for p in packages:
        for output in p["technical_outputs"]:
            deliverables.append({"work_package": p["code"], "deliverable": output, "gate": p["evaluation_gate"]})
    return {
        "program_version": "v0.13-full-semester-equivalent",
        "duration_weeks": weeks,
        "target_workload_hours": target_hours,
        "planned_hours": total_hours,
        "average_hours_per_week": round(total_hours / weeks, 1),
        "work_packages": packages,
        "hours_by_week": hours_by_week,
        "deliverable_count": len(deliverables),
        "deliverables": deliverables,
        "academic_positioning": {
            "project_type": "technical research prototype + startup incubation package",
            "semester_equivalence_rationale": "The project combines software engineering, deterministic code checking, BIM-style data modeling, evaluation, technical writing, and venture validation.",
            "recommended_submission_format": "repository zip + demo video + technical report + incubator one-pager + final oral defense",
        },
    }
