"""Human-in-the-loop waiver and risk-acceptance analytics."""

from __future__ import annotations

from datetime import date
from typing import Any


def _element_id(finding: dict[str, Any]) -> str:
    return str((finding.get("element") or {}).get("id", ""))


def _matches(entry: dict[str, Any], case_name: str, finding: dict[str, Any]) -> bool:
    if entry.get("case") not in {case_name, "*"}:
        return False
    if entry.get("rule_id") not in {finding.get("rule_id"), "*"}:
        return False
    if entry.get("element_id") not in {_element_id(finding), "*"}:
        return False
    return True


def analyze_waiver_register(results: dict[str, Any], waiver_register: list[dict[str, Any]], *, today: str | None = None) -> dict[str, Any]:
    """Map reviewer decisions/waivers to generated findings.

    This does not suppress findings. It records governance state so teams can
    distinguish unresolved defects from intentionally accepted risks.
    """
    today_date = date.fromisoformat(today) if today else date.today()
    applied: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []
    accepted_risk = 0.0
    expired_count = 0
    pending_recheck_count = 0

    for entry in waiver_register:
        hits = []
        for case_name, result in results.items():
            if case_name.startswith("_"):
                continue
            for finding in result.get("findings", []):
                if _matches(entry, case_name, finding):
                    hits.append({"case": case_name, "finding": finding})
        if not hits:
            unmatched.append(entry)
            continue
        expires = entry.get("expires_on")
        expired = bool(expires and date.fromisoformat(expires) < today_date)
        if expired:
            expired_count += 1
        if entry.get("decision") == "requires_recheck":
            pending_recheck_count += len(hits)
        risk = round(sum(float(h["finding"].get("risk_score", 0) or 0) for h in hits), 1)
        if entry.get("decision") in {"waived", "accepted_risk"} and not expired:
            accepted_risk += risk
        applied.append({
            "waiver_id": entry.get("waiver_id"),
            "decision": entry.get("decision"),
            "case": entry.get("case"),
            "rule_id": entry.get("rule_id"),
            "element_id": entry.get("element_id"),
            "owner": entry.get("owner"),
            "reason": entry.get("reason"),
            "expires_on": expires,
            "is_expired": expired,
            "matched_finding_count": len(hits),
            "covered_risk_score": risk,
        })

    return {
        "analysis_type": "human_in_the_loop_waiver_register",
        "waiver_count": len(waiver_register),
        "applied_waiver_count": len(applied),
        "unmatched_waiver_count": len(unmatched),
        "expired_waiver_count": expired_count,
        "pending_recheck_count": pending_recheck_count,
        "accepted_risk_score": round(accepted_risk, 1),
        "governance_warning": expired_count > 0 or len(unmatched) > 0,
        "applied_waivers": applied,
        "unmatched_waivers": unmatched,
    }
