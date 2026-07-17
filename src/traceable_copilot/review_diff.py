"""Design-revision diff.

Compares two compliance reviews of the same project (an earlier revision and a
later one) and classifies every finding as:

* ``introduced``  - a risk present in the new revision but not the old (a
                    regression the new design created);
* ``resolved``    - a risk present in the old revision and gone in the new (the
                    redesign fixed it);
* ``persisting``  - present in both with the same status;
* ``changed``     - present in both but the status or the measured value moved
                    (e.g. a failing door widened but still below target, or a
                    warning escalated to a failure).

This is a core AEC workflow: schematic designs iterate constantly, and the
question reviewers actually ask is not "is this compliant" but "did my last
change make things better or worse." It is only possible because the engine is
deterministic — findings carry stable keys, so two runs are directly
comparable. A stochastic chatbot cannot offer this.
"""

from __future__ import annotations

from typing import Any

# Statuses that represent an open risk (as opposed to pass/info).
_RISK_STATUSES = {"fail", "warning"}


def finding_key(finding: dict[str, Any]) -> tuple[str, str, str]:
    """Stable identity of a finding across revisions: (rule, element type, element id)."""
    element = finding.get("element", {}) or {}
    return (
        str(finding.get("rule_id", finding.get("rule_name", ""))),
        str(element.get("type", "")),
        str(element.get("id", "")),
    )


def _index(findings: list[dict[str, Any]]) -> dict[tuple[str, str, str], dict[str, Any]]:
    out: dict[tuple[str, str, str], dict[str, Any]] = {}
    for f in findings:
        # If duplicate keys occur, keep the most severe / highest risk.
        key = finding_key(f)
        if key not in out or (f.get("risk_score", 0) or 0) > (out[key].get("risk_score", 0) or 0):
            out[key] = f
    return out


def _is_open(finding: dict[str, Any] | None) -> bool:
    return bool(finding) and finding.get("status") in _RISK_STATUSES


def _delta_summary(finding: dict[str, Any]) -> dict[str, Any]:
    return {
        "rule_id": finding.get("rule_id"),
        "rule_name": finding.get("rule_name"),
        "element": finding.get("element"),
        "status": finding.get("status"),
        "measured_value": finding.get("measured_value"),
        "required_value": finding.get("required_value"),
        "unit": finding.get("unit"),
        "risk_score": finding.get("risk_score"),
        "clause_reference": finding.get("clause_reference"),
        "message": finding.get("message"),
    }


def diff_reviews(old_result: dict[str, Any], new_result: dict[str, Any]) -> dict[str, Any]:
    """Diff two review result dicts (each as returned by ``review_drawing``)."""
    old_findings = old_result.get("findings", [])
    new_findings = new_result.get("findings", [])
    old_idx = _index(old_findings)
    new_idx = _index(new_findings)

    introduced: list[dict[str, Any]] = []
    resolved: list[dict[str, Any]] = []
    persisting: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []

    all_keys = set(old_idx) | set(new_idx)
    for key in all_keys:
        old_f = old_idx.get(key)
        new_f = new_idx.get(key)
        old_open = _is_open(old_f)
        new_open = _is_open(new_f)

        if new_open and not old_open:
            introduced.append(_delta_summary(new_f))
        elif old_open and not new_open:
            resolved.append(_delta_summary(old_f))
        elif old_open and new_open:
            status_moved = old_f.get("status") != new_f.get("status")
            value_moved = old_f.get("measured_value") != new_f.get("measured_value")
            if status_moved or value_moved:
                entry = _delta_summary(new_f)
                entry["from"] = {
                    "status": old_f.get("status"),
                    "measured_value": old_f.get("measured_value"),
                    "risk_score": old_f.get("risk_score"),
                }
                # Direction relative to required value (higher measured is usually better
                # for widths/areas; we report raw movement and let the reader judge).
                entry["direction"] = _direction(old_f, new_f)
                changed.append(entry)
            else:
                persisting.append(_delta_summary(new_f))

    def _risk(items: list[dict[str, Any]]) -> float:
        return round(sum((i.get("risk_score") or 0) for i in items), 2)

    old_open_risk = _risk([_delta_summary(f) for f in old_findings if _is_open(f)])
    new_open_risk = _risk([_delta_summary(f) for f in new_findings if _is_open(f)])

    summary = {
        "introduced": len(introduced),
        "resolved": len(resolved),
        "persisting": len(persisting),
        "changed": len(changed),
        "old_open_findings": sum(1 for f in old_findings if _is_open(f)),
        "new_open_findings": sum(1 for f in new_findings if _is_open(f)),
        "old_open_risk": old_open_risk,
        "new_open_risk": new_open_risk,
        "net_risk_delta": round(new_open_risk - old_open_risk, 2),
        "verdict": _verdict(len(introduced), len(resolved), new_open_risk - old_open_risk),
    }
    return {
        "summary": summary,
        "introduced": _sort(introduced),
        "resolved": _sort(resolved),
        "changed": _sort(changed),
        "persisting": _sort(persisting),
        "old_project": old_result.get("project", {}),
        "new_project": new_result.get("project", {}),
    }


def _direction(old_f: dict[str, Any], new_f: dict[str, Any]) -> str:
    old_v, new_v = old_f.get("measured_value"), new_f.get("measured_value")
    sev_rank = {"fail": 2, "warning": 1, "info": 0, "pass": 0}
    old_s = sev_rank.get(old_f.get("status", ""), 0)
    new_s = sev_rank.get(new_f.get("status", ""), 0)
    if new_s < old_s:
        return "improved"
    if new_s > old_s:
        return "worsened"
    if isinstance(old_v, (int, float)) and isinstance(new_v, (int, float)):
        if new_v > old_v:
            return "improved"
        if new_v < old_v:
            return "worsened"
    return "unchanged"


def _verdict(introduced: int, resolved: int, net_risk: float) -> str:
    if introduced == 0 and resolved > 0:
        return "improvement"
    if introduced > 0 and resolved == 0:
        return "regression"
    if net_risk < 0:
        return "net_improvement"
    if net_risk > 0:
        return "net_regression"
    return "no_material_change"


def _sort(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda i: (i.get("risk_score") or 0), reverse=True)


def diff_latest_reviews(store: Any, project_id: str) -> dict[str, Any] | None:
    """Diff the two most recent reviews stored for a project, if at least two exist."""
    reviews = store.list_reviews(project_id)
    if len(reviews) < 2:
        return None
    # list_reviews returns newest-first.
    new_meta, old_meta = reviews[0], reviews[1]
    new_full = store.get_review(new_meta["id"])
    old_full = store.get_review(old_meta["id"])
    if not new_full or not old_full:
        return None
    diff = diff_reviews(old_full, new_full)
    diff["old_review_id"] = old_meta["id"]
    diff["new_review_id"] = new_meta["id"]
    return diff
