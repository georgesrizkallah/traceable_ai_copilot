"""Collaborative review governance — RBAC, threaded comments, conflict
resolution, waivers and finalization gates for a real engineering-office
pilot.

This layer sits ON TOP of the single-reviewer lifecycle (``reviewer_workflow``)
rather than replacing it: that module remains the only writer of a finding's
status and its append-only history. Here we add who is allowed to make which
decision, how disagreements between reviewers surface as an explicit conflict
queue, how accepted risk is recorded as a governed waiver, and the gate that
refuses to call a package complete while real blockers remain.

Boundary, stated plainly: this is still a prototype. Roles are simulated
locally — there is no authentication here and none is faked. The store is a
versioned JSON file with a migration hook; it holds no secrets. What
production would require (SSO/OIDC, per-user credentials, server-side
authorization, tamper-evident audit storage) is documented in
``PRODUCTION_AUTH_REQUIREMENTS`` and surfaced in the app, so the gap between
this simulation and a deployable system is explicit rather than glossed.

Every state-changing function records an audit entry. The audit trail is
append-only and is the single source of truth for "who did what": permission
denials, decisions, comments, waivers and finalization attempts all land in
it.
"""
from __future__ import annotations

import copy
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

from .reviewer_workflow import make_decision, workflow_key

STORE_VERSION = 2

ROLES = ("admin", "lead_reviewer", "discipline_reviewer", "viewer",
         "client_observer")

# capability → roles permitted. Discipline reviewers are additionally scoped
# to their own discipline at call time (see _discipline_ok).
PERMISSIONS: dict[str, tuple[str, ...]] = {
    "accept_finding": ("admin", "lead_reviewer", "discipline_reviewer"),
    "reject_finding": ("admin", "lead_reviewer", "discipline_reviewer"),
    "resolve_finding": ("admin", "lead_reviewer", "discipline_reviewer"),
    "approve_assumption": ("admin", "lead_reviewer"),
    "approve_rulepack": ("admin", "lead_reviewer"),
    "waive_finding": ("admin", "lead_reviewer"),
    "export_final_report": ("admin", "lead_reviewer"),
    "comment": ("admin", "lead_reviewer", "discipline_reviewer",
                "client_observer"),
    "view": ROLES,
}

PRODUCTION_AUTH_REQUIREMENTS = {
    "identity": "SSO via OIDC/SAML (e.g. Entra ID, Okta); no local passwords",
    "authorization": "server-side enforcement of these capabilities per "
                     "authenticated user and project membership — the client "
                     "must never be trusted to self-assert a role",
    "audit": "append-only, tamper-evident storage (hash-chained or WORM); "
             "the JSON prototype store is not tamper-evident",
    "data": "per-project row-level isolation and encryption at rest; the "
            "prototype JSON store is single-tenant and unencrypted",
    "note": "this module SIMULATES roles locally for a pilot; it authenticates "
            "no one and must not be exposed as a security boundary",
}


def _uid(prefix: str, *parts: Any) -> str:
    return f"{prefix}-{hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()[:10]}"


# --------------------------------------------------------------- store
def new_store(project: str) -> dict[str, Any]:
    return {"store_version": STORE_VERSION, "project": project,
            "users": {}, "decisions": {}, "comments": {}, "waivers": [],
            "audit": [], "conflicts": []}


def _migrate(store: dict[str, Any]) -> dict[str, Any]:
    v = store.get("store_version", 1)
    if v < 2:
        store.setdefault("waivers", [])
        store.setdefault("conflicts", [])
        store.setdefault("comments", {})
        store["store_version"] = 2
    return store


def load_store(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    return _migrate(json.loads(p.read_text()))


def save_store(store: dict[str, Any], path: str | Path) -> Path:
    p = Path(path)
    p.write_text(json.dumps(store, indent=2, sort_keys=True, default=str))
    return p


def add_user(store: dict[str, Any], username: str, role: str,
             discipline: str = "") -> dict[str, Any]:
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    store["users"][username] = {"role": role, "discipline": discipline}
    _audit(store, username, "add_user", detail={"role": role,
                                                "discipline": discipline})
    return store["users"][username]


# --------------------------------------------------------------- audit
def _audit(store: dict[str, Any], actor: str, action: str,
           target: str = "", detail: dict[str, Any] | None = None,
           allowed: bool = True, timestamp: str | None = None) -> None:
    store.setdefault("audit", []).append({
        "seq": len(store.get("audit", [])) + 1,
        "actor": actor, "action": action, "target": target,
        "allowed": allowed, "detail": detail or {},
        "timestamp": timestamp})


# --------------------------------------------------------------- RBAC
class PermissionError_(Exception):
    pass


def _role(store: dict[str, Any], username: str) -> str:
    u = store["users"].get(username)
    if not u:
        raise PermissionError_(f"unknown user {username!r}")
    return u["role"]


def _discipline_ok(store: dict[str, Any], username: str,
                   finding: dict[str, Any] | None) -> bool:
    u = store["users"].get(username, {})
    if u.get("role") != "discipline_reviewer":
        return True
    if finding is None:
        return True
    # a discipline reviewer may only act on findings in their own discipline
    return not u.get("discipline") or \
        str(finding.get("discipline", "")) == u["discipline"]


def can(store: dict[str, Any], username: str, capability: str,
        finding: dict[str, Any] | None = None) -> bool:
    role = _role(store, username)
    if role not in PERMISSIONS.get(capability, ()):
        return False
    return _discipline_ok(store, username, finding)


def require(store: dict[str, Any], username: str, capability: str,
            finding: dict[str, Any] | None = None,
            timestamp: str | None = None) -> None:
    if not can(store, username, capability, finding):
        _audit(store, username, f"denied:{capability}",
               target=workflow_key(finding) if finding else "",
               allowed=False, timestamp=timestamp)
        raise PermissionError_(
            f"user {username!r} (role {store['users'].get(username, {}).get('role')}) "
            f"may not {capability}"
            + (" for this discipline" if finding is not None
               and not _discipline_ok(store, username, finding) else ""))


# ------------------------------------------------- governed decisions
_STATUS_CAP = {"accepted": "accept_finding",
               "rejected_false_positive": "reject_finding",
               "resolved": "resolve_finding",
               "requires_information": "accept_finding",
               "assigned": "accept_finding",
               "in_progress": "accept_finding",
               "deferred": "accept_finding", "closed": "resolve_finding"}


def submit_decision(store: dict[str, Any], username: str,
                    finding: dict[str, Any], new_status: str,
                    *, comment: str = "", reason: str = "",
                    resolution_note: str = "",
                    linked_items: list[str] | None = None,
                    timestamp: str | None = None) -> dict[str, Any]:
    """A permission-checked, conflict-aware wrapper around the single-reviewer
    writer. Detects when this decision conflicts with a different reviewer's
    prior decision and records it in the conflict queue (the decision still
    lands — conflicts are surfaced for a lead to resolve, not silently
    dropped)."""
    cap = _STATUS_CAP.get(new_status, "accept_finding")
    require(store, username, cap, finding, timestamp=timestamp)
    key = workflow_key(finding)
    prior = store["decisions"].get(key, {})
    prior_status = prior.get("current_review_status", "open")
    prior_reviewers = {h["reviewer"] for h in prior.get("decision_history", [])}

    conflict = None
    if prior_status in ("accepted", "rejected_false_positive",
                        "resolved") \
            and new_status in ("accepted",
                               "rejected_false_positive", "resolved") \
            and new_status != prior_status \
            and prior_reviewers and username not in prior_reviewers:
        conflict = {
            "conflict_id": _uid("CONF", key, prior_status, new_status),
            "finding": key,
            "reviewer_a": sorted(prior_reviewers)[0],
            "decision_a": prior_status,
            "reviewer_b": username, "decision_b": new_status,
            "status": "open", "reason": "two reviewers reached conflicting "
                                        "dispositions on the same finding"}
        store.setdefault("conflicts", []).append(conflict)

    rec = make_decision(store["decisions"], key, new_status, username,
                        comment=comment, reason=reason,
                        resolution_note=resolution_note,
                        linked_items=linked_items, timestamp=timestamp)
    _audit(store, username, f"decision:{new_status}", target=key,
           detail={"conflict": bool(conflict)}, timestamp=timestamp)
    return {"decision": rec, "conflict": conflict}


def resolve_conflict(store: dict[str, Any], username: str, conflict_id: str,
                     resolution: str, rationale: str,
                     timestamp: str | None = None) -> dict[str, Any]:
    require(store, username, "resolve_finding", timestamp=timestamp)
    if _role(store, username) not in ("admin", "lead_reviewer"):
        raise PermissionError_("only a lead reviewer or admin resolves "
                               "conflicts")
    if not rationale.strip():
        raise ValueError("resolving a conflict requires a rationale")
    c = next(c for c in store["conflicts"]
             if c["conflict_id"] == conflict_id)
    c["status"] = "resolved"
    c["resolved_by"] = username
    c["resolution"] = resolution
    c["rationale"] = rationale
    _audit(store, username, "resolve_conflict", target=c["finding"],
           detail={"resolution": resolution}, timestamp=timestamp)
    return c


# --------------------------------------- decision invalidation (drift)
def invalidate_stale_decisions(store: dict[str, Any],
                               findings: list[dict[str, Any]],
                               timestamp: str | None = None
                               ) -> list[dict[str, Any]]:
    """A resolved/accepted decision is invalidated when the finding it was
    made on has since had an assumption changed or its extraction rejected —
    a prior disposition cannot outlive the evidence it rested on."""
    invalidated = []
    fmap = {workflow_key(f): f for f in findings}
    for key, rec in store["decisions"].items():
        status = rec.get("current_review_status")
        if status not in ("accepted", "resolved"):
            continue
        f = fmap.get(key)
        if not f:
            continue
        drift = None
        if f.get("assumption_invalidated"):
            drift = "an assumption this decision relied on was rejected"
        elif f.get("extraction_invalidated"):
            drift = "the extraction this decision relied on was rejected"
        if drift:
            rec["current_review_status"] = "reopened_evidence_changed"
            rec.setdefault("invalidations", []).append(
                {"from_status": status, "reason": drift,
                 "timestamp": timestamp})
            rec["decision_history"] = list(rec["decision_history"]) + [{
                "timestamp": timestamp, "reviewer": "system",
                "previous_status": status,
                "new_status": "reopened_evidence_changed",
                "comment": drift, "changed_fields": ["current_review_status"]}]
            invalidated.append({"finding": key, "reason": drift})
            _audit(store, "system", "invalidate_decision", target=key,
                   detail={"reason": drift}, timestamp=timestamp)
    return invalidated


# --------------------------------------------------- threaded comments
def add_comment(store: dict[str, Any], username: str, finding_key: str,
                text: str, *, parent_id: str | None = None,
                discipline: str = "", mentions: list[str] | None = None,
                assign_to: str = "", timestamp: str | None = None
                ) -> dict[str, Any]:
    require(store, username, "comment", timestamp=timestamp)
    if not text.strip():
        raise ValueError("a comment cannot be empty")
    cid = _uid("CMT", finding_key, username, text, len(
        store["comments"].get(finding_key, [])))
    entry = {"comment_id": cid, "finding": finding_key, "author": username,
             "text": text, "parent_id": parent_id, "discipline": discipline,
             "mentions": sorted(mentions or []), "assigned_to": assign_to,
             "resolved": False, "timestamp": timestamp}
    store.setdefault("comments", {}).setdefault(finding_key, []).append(entry)
    _audit(store, username, "comment", target=finding_key,
           detail={"mentions": entry["mentions"], "assign_to": assign_to},
           timestamp=timestamp)
    return entry


def resolve_comment(store: dict[str, Any], username: str, finding_key: str,
                    comment_id: str, timestamp: str | None = None) -> None:
    require(store, username, "comment", timestamp=timestamp)
    for c in store["comments"].get(finding_key, []):
        if c["comment_id"] == comment_id:
            c["resolved"] = True
            _audit(store, username, "resolve_comment", target=comment_id,
                   timestamp=timestamp)
            return
    raise KeyError(comment_id)


def unresolved_comment_count(store: dict[str, Any],
                             finding_key: str | None = None) -> int:
    keys = [finding_key] if finding_key else list(store.get("comments", {}))
    return sum(1 for k in keys for c in store["comments"].get(k, [])
               if not c["resolved"])


def assigned_to(store: dict[str, Any], username: str) -> dict[str, Any]:
    findings = sorted({c["finding"] for cs in store["comments"].values()
                       for c in cs
                       if c.get("assigned_to") == username
                       or username in c.get("mentions", [])})
    decisions = sorted(k for k, r in store["decisions"].items()
                       if r.get("assigned_to") == username)
    return {"user": username, "mentioned_or_assigned_findings": findings,
            "assigned_decisions": decisions}


# ----------------------------------------------------------- waivers
_WAIVER_REQUIRED = ("finding_id", "reason", "risk_accepted", "approver",
                    "residual_risk")


def create_waiver(store: dict[str, Any], approver: str, *,
                  finding_id: str, reason: str, risk_accepted: str,
                  residual_risk: str, affected_disciplines: list[str] | None
                  = None, expiry: str = "", revision_scope: str = "",
                  timestamp: str | None = None) -> dict[str, Any]:
    require(store, approver, "waive_finding", timestamp=timestamp)
    fields = {"finding_id": finding_id, "reason": reason,
              "risk_accepted": risk_accepted, "approver": approver,
              "residual_risk": residual_risk}
    missing = [k for k in _WAIVER_REQUIRED if not str(fields[k]).strip()]
    if missing:
        raise ValueError(f"a waiver requires all of {_WAIVER_REQUIRED}; "
                         f"missing: {missing}")
    waiver = {"waiver_id": _uid("WVR", finding_id, approver, reason),
              **fields,
              "affected_disciplines": sorted(affected_disciplines or []),
              "expiry": expiry, "revision_scope": revision_scope,
              "active": True, "timestamp": timestamp}
    store.setdefault("waivers", []).append(waiver)
    _audit(store, approver, "waive", target=finding_id,
           detail={"waiver_id": waiver["waiver_id"]}, timestamp=timestamp)
    return waiver


def _waived_keys(store: dict[str, Any]) -> set[str]:
    return {w["finding_id"] for w in store.get("waivers", [])
            if w.get("active")}


# ------------------------------------------------ finalization gate
def finalization_status(store: dict[str, Any],
                        findings: list[dict[str, Any]],
                        review: dict[str, Any] | None = None
                        ) -> dict[str, Any]:
    """Compute — do not assert — whether the package may be marked complete.
    Blockers: critical/high OPEN findings, unconfirmed high-risk assumptions,
    rejected extraction dependencies, and missing design-basis blockers, each
    unless an active waiver covers that finding."""
    waived = _waived_keys(store)
    decisions = store.get("decisions", {})
    disposed = ("accepted", "resolved", "rejected_false_positive",
                "closed", "deferred")
    blockers: list[dict[str, Any]] = []

    def _open(f: dict[str, Any]) -> bool:
        key = workflow_key(f)
        if key in waived:
            return False
        return decisions.get(key, {}).get("current_review_status",
                                          "open") not in disposed

    for f in findings:
        key = workflow_key(f)
        sev = str(f.get("severity", "")).lower()
        status = str(f.get("status", ""))
        rid = str(f.get("rule_id", ""))
        if sev in ("critical", "high") and status in ("fail", "warning") \
                and _open(f):
            blockers.append({"finding": key, "kind": "open_high_severity",
                             "severity": sev})
        elif f.get("assumption_invalidated") and _open(f):
            blockers.append({"finding": key,
                             "kind": "invalidated_assumption"})
        elif f.get("extraction_invalidated") and _open(f):
            blockers.append({"finding": key,
                             "kind": "rejected_extraction_dependency"})
        elif rid.startswith("DB-MISSING") \
                and str(f.get("severity", "")).lower() == "critical" \
                and _open(f):
            blockers.append({"finding": key,
                             "kind": "missing_design_basis_blocker"})

    unresolved_conflicts = [c for c in store.get("conflicts", [])
                            if c.get("status") == "open"]
    open_comments = unresolved_comment_count(store)
    can_finalize = not blockers and not unresolved_conflicts
    return {"can_finalize": can_finalize,
            "blockers": blockers,
            "unresolved_conflicts": len(unresolved_conflicts),
            "unresolved_comments": open_comments,
            "active_waivers": len(_waived_keys(store)),
            "explanation": "package complete is permitted only when no "
                           "critical/high finding is open, no evidence-"
                           "invalidated decision stands, no design-basis "
                           "blocker remains and no conflict is open — each "
                           "clearable by disposition or an explicit waiver"}


def finalize_package(store: dict[str, Any], username: str,
                     findings: list[dict[str, Any]],
                     timestamp: str | None = None) -> dict[str, Any]:
    require(store, username, "export_final_report", timestamp=timestamp)
    st = finalization_status(store, findings)
    if not st["can_finalize"]:
        _audit(store, username, "finalize_blocked",
               detail={"blockers": len(st["blockers"])}, timestamp=timestamp)
        raise ValueError(
            f"review package cannot be marked complete: "
            f"{len(st['blockers'])} blocker(s), "
            f"{st['unresolved_conflicts']} open conflict(s). Dispose or "
            f"waive each blocker first.")
    store["finalized"] = {"by": username, "timestamp": timestamp,
                          "waivers_relied_on": sorted(_waived_keys(store))}
    _audit(store, username, "finalize_package", timestamp=timestamp)
    return store["finalized"]


# ------------------------------------------- apply to a live review
def apply_collaboration(review: dict[str, Any],
                        store: dict[str, Any]) -> dict[str, Any]:
    """Overlay the store's decisions, waivers and comment counts onto a
    review's findings for reporting — non-destructive, returns a copy."""
    r = copy.deepcopy(review)
    waived = _waived_keys(store)
    for f in r.get("findings", []):
        key = workflow_key(f)
        dec = store["decisions"].get(key)
        if dec:
            f["current_review_status"] = dec["current_review_status"]
            f["decision_history"] = dec.get("decision_history", [])
        if key in waived:
            f["waived"] = True
        f["unresolved_comments"] = unresolved_comment_count(store, key)
    r["collaboration"] = {
        "finalization": finalization_status(store, r.get("findings", []),
                                            review),
        "waivers": store.get("waivers", []),
        "open_conflicts": [c for c in store.get("conflicts", [])
                           if c.get("status") == "open"]}
    return r
