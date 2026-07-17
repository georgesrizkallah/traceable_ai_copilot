"""Multi-tenant SaaS governance and entitlement simulation."""

from __future__ import annotations

from typing import Any


def build_tenant_governance(accounts: list[dict[str, Any]], jurisdiction_matrix: dict[str, Any], release_gate: dict[str, Any]) -> dict[str, Any]:
    packs = {p["pack_id"]: p for p in jurisdiction_matrix.get("packs", [])}
    readiness = []
    for account in accounts:
        target = str(account.get("target_rulepack", ""))
        allowed = []
        blocked = []
        for pack_id, pack in packs.items():
            if pack_id in target or pack.get("status") in {"demo", "discovery"}:
                if pack.get("status") in {"demo", "discovery"}:
                    allowed.append({"pack_id": pack_id, "mode": "advisory_pilot", "restriction": pack.get("legal_use")})
                else:
                    blocked.append({"pack_id": pack_id, "reason": pack.get("status")})
        readiness_score = 70 + min(20, int(account.get("seat_count", 1))) - (10 if blocked else 0)
        readiness.append({
            "account_id": account.get("account_id"),
            "segment": account.get("segment"),
            "region": account.get("region"),
            "seat_count": account.get("seat_count"),
            "pilot_goal": account.get("pilot_goal"),
            "allowed_rulepacks": allowed,
            "blocked_rulepacks": blocked,
            "data_residency_mode": "single-tenant logical isolation; customer model files encrypted at rest in production roadmap",
            "readiness_score": max(0, min(100, readiness_score)),
        })
    return {
        "governance_version": "tenant-governance-v0.7",
        "release_gate_status": release_gate.get("release_status", release_gate.get("status")),
        "tenant_count": len(accounts),
        "default_contract_mode": "advisory design-risk review only; no professional certification; human sign-off required",
        "tenant_readiness": readiness,
        "platform_controls": [
            "organization-level workspaces",
            "rulepack entitlement enforcement",
            "audit manifest per review",
            "human waiver register",
            "export controls for issue tracking and BCF roadmap",
        ],
    }
