"""Human Reviewer Workflow and Finding Lifecycle.

The engines produce findings; humans determine what happens to them. This
module makes that boundary operational and auditable:

    **The copilot produces preliminary findings. Human reviewer decisions
    determine project action status.**

Every finding carries a review lifecycle alongside — never instead of — its
machine status: ``original_status`` is the engine's verdict and is immutable
here; ``current_review_status`` is the human decision state, starting at
``open`` for every generated finding. No finding is final until a reviewer
accepts or resolves it, and the constraints are enforced at decision time,
not requested politely: a rejection **requires** a reason, a resolution
**requires** a note, and a requires-information decision **requires** links
to actual missing inputs or assumption entries on the finding.

Decision history is append-only by construction: ``make_decision`` is the
only writer, it validates the transition, and it appends a record
(reviewer, previous → new status, comment, changed fields, reviewer-supplied
timestamp) without ever touching prior entries — the immutability the audit
claim needs, asserted by test.

Keys and time, two deliberate deviations from the brief's letter in service
of its intent: decisions are keyed by the stable composite
``rule_id@element_id`` rather than the positional finding_id, so a decision
survives re-runs and minor revisions of the same design (the
``linked_revision`` intent); and every timestamp is **reviewer-supplied
metadata**, never a clock read — the platform's bit-for-bit replay guarantee
forbids wallclocks in the review path, and a decision's time is part of the
human's input, not the machine's state.

Persistence is prototype-grade JSON (the platform is stateless per review):
``save_decisions``/``load_decisions`` round-trip the decisions object, and
the application path is a review parameter like every other governance
input, so reviewer decisions flow into the sealed manifest and move the
audit root.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

BOUNDARY_STATEMENT = ("The copilot produces preliminary findings. Human "
                      "reviewer decisions determine project action status.")

STATUSES = ("open", "accepted", "rejected_false_positive",
            "requires_information", "assigned", "in_progress", "resolved",
            "deferred", "closed")

_TERMINAL = ("resolved", "closed", "rejected_false_positive")


def workflow_key(finding: dict[str, Any]) -> str:
    return (f"{finding.get('rule_id')}"
            f"@{(finding.get('element') or {}).get('id', '?')}")


def make_decision(decisions: dict[str, dict[str, Any]], key: str,
                  new_status: str, reviewer: str,
                  comment: str = "", reason: str = "",
                  resolution_note: str = "",
                  linked_items: list[str] | None = None,
                  assigned_to: str = "", assigned_discipline: str = "",
                  due_date: str = "", linked_revision: str = "",
                  timestamp: str | None = None) -> dict[str, Any]:
    """The only writer. Validates the decision, appends to history, never
    mutates prior history entries."""
    if new_status not in STATUSES:
        raise ValueError(f"unknown review status: {new_status!r}")
    if not reviewer:
        raise ValueError("a decision requires a named reviewer")
    if new_status == "rejected_false_positive" and not reason.strip():
        raise ValueError("rejecting a finding as false positive requires a "
                         "reason — silence is not a review decision")
    if new_status == "resolved" and not resolution_note.strip():
        raise ValueError("resolving a finding requires a resolution note — "
                         "what was done, not just that it is done")
    if new_status == "requires_information" and not linked_items:
        raise ValueError("requires_information must link to the finding's "
                         "missing inputs or assumption entries")
    rec = decisions.setdefault(key, {"current_review_status": "open",
                                     "decision_history": []})
    prev = rec.get("current_review_status", "open")
    changed = {"current_review_status": new_status}
    for field, val in [("assigned_to", assigned_to),
                       ("assigned_discipline", assigned_discipline),
                       ("reviewer_comment", comment),
                       ("reviewer_decision_reason", reason),
                       ("resolution_note", resolution_note),
                       ("due_date", due_date),
                       ("linked_revision", linked_revision),
                       ("linked_items", linked_items or [])]:
        if val:
            rec[field] = val
            changed[field] = val
    rec["current_review_status"] = new_status
    rec.setdefault("created_at", timestamp)
    rec["updated_at"] = timestamp
    rec["decision_history"] = list(rec["decision_history"]) + [{
        "timestamp": timestamp, "reviewer": reviewer,
        "previous_status": prev, "new_status": new_status,
        "comment": comment, "changed_fields": sorted(changed.keys()),
    }]
    return rec


def apply_review_decisions(findings: list[dict[str, Any]],
                           decisions: dict[str, dict[str, Any]] | None
                           ) -> list[str]:
    """Annotate every finding with its lifecycle state (open by default) and
    validate requires-information links against the finding's actual missing
    inputs and assumptions. Returns validation problems (empty = clean)."""
    problems: list[str] = []
    decisions = decisions or {}
    for f in findings:
        key = workflow_key(f)
        f["original_status"] = f.get("original_status", f.get("status"))
        rec = decisions.get(key)
        if not rec:
            f["current_review_status"] = "open"
            f["decision_history"] = []
            continue
        f["current_review_status"] = rec.get("current_review_status", "open")
        for field in ("assigned_to", "assigned_discipline", "reviewer_comment",
                      "reviewer_decision_reason", "resolution_note",
                      "due_date", "linked_revision", "created_at",
                      "updated_at"):
            if rec.get(field):
                f[field] = rec[field]
        f["decision_history"] = list(rec.get("decision_history", []))
        if f["current_review_status"] == "requires_information":
            valid_targets = set(f.get("missing_inputs") or []) \
                | set(f.get("assumption_ids") or []) \
                | set(f.get("required_inputs") or [])
            bad = [x for x in rec.get("linked_items", [])
                   if x not in valid_targets]
            if bad:
                problems.append(
                    f"{key}: requires_information links {bad} match no "
                    f"missing input or assumption on the finding")
    return problems


def workflow_rollup(findings: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {s: sum(1 for f in findings
                     if f.get("current_review_status") == s) for s in STATUSES}
    open_high = sum(1 for f in findings
                    if f.get("current_review_status") == "open"
                    and str(f.get("severity", "")).lower() in ("critical", "high"))
    return {"counts": counts,
            "generated": len(findings),
            "human_reviewed": sum(1 for f in findings
                                  if f.get("current_review_status") != "open"),
            "accepted": counts["accepted"],
            "final": sum(counts[s] for s in _TERMINAL),
            "open_high_severity": open_high,
            "boundary_statement": BOUNDARY_STATEMENT}


def save_decisions(path: str | Path,
                   decisions: dict[str, dict[str, Any]]) -> Path:
    p = Path(path)
    p.write_text(json.dumps(decisions, indent=2, sort_keys=True, default=str))
    return p


def load_decisions(path: str | Path) -> dict[str, dict[str, Any]]:
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else {}
