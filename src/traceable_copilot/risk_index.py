"""Project risk profile — the executive read-out over a review.

Aggregates the per-finding output into the figures a decision-maker actually
wants: an overall compliance rate, severity-weighted risk concentrated by
discipline, the worst open issues, and a cross-discipline *coordination matrix*
showing which pairs of trades are in conflict. Every number is a transparent
function of the findings (no hidden weighting), so the dashboard it feeds is as
auditable as the findings themselves.
"""

from __future__ import annotations

from datetime import datetime, timezone
from itertools import combinations
from typing import Any

_SEV_WEIGHT = {"fail": 1.0, "warning": 0.4, "info": 0.1, "pass": 0.0}


def _open(findings):
    return [f for f in findings if f.get("status") in ("fail", "warning")]


def compute_risk_profile(findings: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(findings)
    by_sev = {"fail": 0, "warning": 0, "info": 0, "pass": 0}
    for f in findings:
        by_sev[f.get("status", "info")] = by_sev.get(f.get("status", "info"), 0) + 1

    decided = by_sev["fail"] + by_sev["warning"] + by_sev["pass"]
    compliance_rate = round(100.0 * by_sev["pass"] / decided, 1) if decided else 100.0

    # severity-weighted risk = sum(risk_score x severity weight) over open findings
    def wr(items):
        return round(sum((f.get("risk_score", 0) or 0) * _SEV_WEIGHT.get(f.get("status"), 0)
                         for f in items), 1)

    by_discipline: dict[str, dict[str, Any]] = {}
    for f in findings:
        d = f.get("discipline", "architectural")
        b = by_discipline.setdefault(d, {"total": 0, "fail": 0, "warning": 0, "info": 0,
                                         "pass": 0, "weighted_risk": 0.0})
        b[f.get("status", "info")] = b.get(f.get("status", "info"), 0) + 1
        b["total"] += 1
    for d, b in by_discipline.items():
        b["weighted_risk"] = wr([f for f in findings if f.get("discipline", "architectural") == d])

    open_f = _open(findings)
    top = sorted(open_f, key=lambda f: f.get("risk_score", 0) or 0, reverse=True)[:10]
    top_findings = [{
        "rule_id": f.get("rule_id"), "discipline": f.get("discipline"),
        "status": f.get("status"), "risk_score": f.get("risk_score"),
        "element": (f.get("element") or {}).get("id"),
        "message": f.get("message"), "clause": f.get("clause_reference"),
        "priority": f.get("priority"),
    } for f in top]

    # coordination matrix: discipline-pair -> conflict tally from coordination findings
    matrix: dict[str, dict[str, Any]] = {}
    disciplines_in_play = sorted({f.get("discipline", "architectural") for f in findings
                                  if f.get("discipline") != "coordination"})
    for f in findings:
        if f.get("discipline") != "coordination":
            continue
        involved = f.get("disciplines_involved", [])
        pairs = combinations(sorted(set(involved)), 2) if len(set(involved)) > 1 else \
            [(involved[0], involved[0])] if involved else []
        for a, b in pairs:
            key = f"{a}|{b}"
            cell = matrix.setdefault(key, {"a": a, "b": b, "count": 0, "fail": 0,
                                           "warning": 0, "pass": 0, "weighted_risk": 0.0})
            cell["count"] += 1
            cell[f.get("status", "pass")] = cell.get(f.get("status", "pass"), 0) + 1
            cell["weighted_risk"] += (f.get("risk_score", 0) or 0) * _SEV_WEIGHT.get(f.get("status"), 0)
    for cell in matrix.values():
        cell["weighted_risk"] = round(cell["weighted_risk"], 1)

    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "overall": {
            "total_findings": total,
            "compliance_rate": compliance_rate,
            "open_issues": by_sev["fail"] + by_sev["warning"],
            "failures": by_sev["fail"], "warnings": by_sev["warning"],
            "passes": by_sev["pass"],
            "weighted_risk": wr(open_f),
            "top_findings": top_findings,
        },
        "by_severity": by_sev,
        "by_discipline": dict(sorted(by_discipline.items(),
                                     key=lambda kv: kv[1]["weighted_risk"], reverse=True)),
        "coordination_matrix": matrix,
        "disciplines_in_play": disciplines_in_play,
    }
