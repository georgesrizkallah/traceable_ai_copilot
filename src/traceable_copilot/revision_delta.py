"""Revision Comparison and Finding Delta (the layer above review_diff).

Design review is iterative: the question a reviewer actually asks of revision
B is not "what are the findings" but "what changed since A — what did the
design fix, what did it break, and what merely *disappeared*". This module
answers that on top of the existing finding-level diff engine, reusing its
stable identity (``review_diff.finding_key`` = rule, element type, element
id — text-independent by construction, and discipline is functionally
determined by rule_id through the ownership map, so one identity logic
serves both modules; two diff engines with different answers would be worse
than none).

What this layer adds:

* **Field-level change categories** on persisting findings: severity,
  confidence, computed quantities, evidence/clause, linked assumptions,
  extraction reliability, and human review status — each reported as
  from → to, so "the finding persisted" never hides "but its basis moved".
* **The professional disambiguation of disappearance.** A finding that is
  absent from the current review is NOT called resolved by default:
  - ``resolved_by_design_change`` — the element still exists in the current
    model (or a matching pass finding exists), so the violation genuinely
    went away;
  - ``not_verifiable_missing_current_data`` — the element or its required
    inputs vanished from the current model: the check could not re-run, and
    absence of a finding is absence of verification, not resolution;
  - ``not_present_in_current_review`` — the rule family did not apply in the
    current run (scope/selection changed).
* **Workflow-aware resolution**: a finding whose reviewer status moved to
  resolved/closed is reported through the workflow delta even while the
  machine finding persists — the human lifecycle and the machine diff are
  different facts and are never conflated.

The delta attaches to the current review (``attach_revision_delta``) so the
Lead Reviewer can state it, the report can carry the Revision Delta section,
and the sealed manifest covers the comparison the reader relied on.
"""
from __future__ import annotations

from typing import Any

from .review_diff import diff_reviews, finding_key

_FIELD_CATEGORIES: list[tuple[str, Any]] = [
    ("severity", lambda f: str(f.get("severity", "")).lower()),
    ("confidence", lambda f: f.get("confidence")),
    ("computed_quantity", lambda f: (f.get("measured_value"),
                                     f.get("calculation"))),
    ("evidence_clause", lambda f: f.get("clause_reference")),
    ("assumptions", lambda f: tuple(sorted(f.get("assumption_ids") or []))),
    ("extraction_confidence", lambda f: f.get("extraction_reliability")),
    ("human_review_status", lambda f: f.get("current_review_status")),
]


def _is_aggregate(eid: str) -> bool:
    return not any(ch.isdigit() for ch in eid) or eid in (
        "design_basis", "structural_system", "metadata")


def _is_high(sev: Any, status: Any = None) -> bool:
    """High-severity across both schema conventions: the compact engines say
    Critical/High; the architectural engine expresses severity through its
    fail status."""
    s = str(sev or "").lower()
    return s in ("critical", "high") or str(status or sev or "").lower() == "fail"


def compute_revision_delta(prev_review: dict[str, Any],
                           curr_review: dict[str, Any]) -> dict[str, Any]:
    base = diff_reviews(prev_review, curr_review)
    prev_idx = {finding_key(f): f for f in prev_review.get("findings", [])}
    curr_idx = {finding_key(f): f for f in curr_review.get("findings", [])}
    curr_design = curr_review.get("design") or {}

    # field-level changes on findings present in both revisions
    field_changes: list[dict[str, Any]] = []
    for key in sorted(set(prev_idx) & set(curr_idx)):
        old, new = prev_idx[key], curr_idx[key]
        changes = {}
        for name, getter in _FIELD_CATEGORIES:
            a, b = getter(old), getter(new)
            if a != b:
                changes[name] = {"from": a, "to": b}
        if changes:
            field_changes.append({
                "key": "@".join(key), "rule_id": new.get("rule_id"),
                "element": (new.get("element") or {}).get("id"),
                "discipline": new.get("discipline"),
                "severity": new.get("severity"),
                "changes": changes})
    unchanged = [
        "@".join(k) for k in sorted(set(prev_idx) & set(curr_idx))
        if not any(g(prev_idx[k]) != g(curr_idx[k])
                   for _n, g in _FIELD_CATEGORIES)
        and prev_idx[k].get("status") == curr_idx[k].get("status")]

    # professional disappearance classification
    disappeared: list[dict[str, Any]] = []
    for key in sorted(set(prev_idx) - set(curr_idx)):
        old = prev_idx[key]
        element = old.get("element") or {}
        eid = str(element.get("id", ""))
        elem_present = _element_present(curr_design, eid)
        suspect = bool((curr_design.get("_drawing_intelligence") or {})
                       .get("refused_pages")) or str(
            (curr_design.get("ingestion") or {}).get("confidence", "")
        ) in ("low", "none")
        if old.get("status") not in ("fail", "warning"):
            cls = "not_present_in_current_review"
        elif elem_present:
            cls = "resolved_by_design_change"
        elif suspect:
            # the element is gone AND the current extraction environment is
            # itself suspect (refused pages / low ingestion confidence): the
            # honest reading is extraction failure, not design change
            cls = "not_verifiable_extraction_failure"
        else:
            cls = "not_verifiable_missing_current_data"
        disappeared.append({
            "key": "@".join(key), "rule_id": old.get("rule_id"),
            "element": eid, "severity": old.get("severity"),
            "previous_status": old.get("status"),
            "classification": cls,
            "note": {"not_verifiable_extraction_failure":
                     "the current revision's extraction was itself unreliable "
                     "(refused pages or low ingestion confidence) — the "
                     "element may still exist on the drawing; fix the "
                     "extraction before reading anything into its absence",
                     "resolved_by_design_change":
                     "the element remains in the current model and the "
                     "violation no longer occurs",
                     "not_verifiable_missing_current_data":
                     "the element or its inputs are absent from the current "
                     "model — absence of a finding is not resolution",
                     "not_present_in_current_review":
                     "the previous entry was informational or the rule scope "
                     "changed"}[cls]})

    high = lambda f: _is_high(f.get("severity"), f.get("status"))
    delta = {
        **base,
        "field_changes": field_changes,
        "unchanged": unchanged,
        "disappeared_classified": disappeared,
        "delta_summary": {
            "introduced": base["summary"]["introduced"],
            "resolved_by_design_change": sum(
                1 for d in disappeared
                if d["classification"] == "resolved_by_design_change"),
            "not_verifiable": sum(
                1 for d in disappeared
                if d["classification"].startswith("not_verifiable")),
            "extraction_failures": sum(
                1 for d in disappeared
                if d["classification"] == "not_verifiable_extraction_failure"),
            "persisting": base["summary"]["persisting"],
            "field_changes": len(field_changes),
            "unchanged": len(unchanged),
            "new_high": sum(1 for f in curr_review.get("findings", [])
                            if finding_key(f) not in prev_idx and high(f)),
            "resolved_high": sum(1 for d in disappeared
                                 if d["classification"] ==
                                 "resolved_by_design_change"
                                 and _is_high(d.get("severity"),
                                              d.get("previous_status"))),
            "persisting_open_high": sum(
                1 for f in curr_review.get("findings", [])
                if finding_key(f) in prev_idx and high(f)
                and f.get("status") in ("fail", "warning")
                and f.get("current_review_status", "open")
                not in ("resolved", "closed", "rejected_false_positive")),
        },
    }
    return delta


def _element_present(design: dict[str, Any], eid: str) -> bool:
    collections = ("rooms", "doors", "members", "steel_members", "connections",
                   "foundations", "site_access_points", "internal_roads",
                   "pedestrian_routes")
    ids = {str(o.get("id")) for c in collections for o in design.get(c) or []}
    return eid in ids or _is_aggregate(eid)


def attach_revision_delta(curr_review: dict[str, Any],
                          prev_review: dict[str, Any]) -> dict[str, Any]:
    delta = compute_revision_delta(prev_review, curr_review)
    curr_review["revision_delta"] = delta
    curr_review.setdefault("summary", {})["revision_delta"] = delta["delta_summary"]
    (curr_review.get("design") or {}).setdefault("_revision_delta", delta)
    return delta


def revision_delta_markdown(delta: dict[str, Any]) -> str:
    """The report's Revision Delta section."""
    s = delta.get("delta_summary") or {}
    lines = ["## Revision Delta", ""]
    lines.append(f"**Executive summary of changes.** {s.get('introduced', 0)} "
                 f"finding(s) introduced ({s.get('new_high', 0)} critical/high); "
                 f"{s.get('resolved_by_design_change', 0)} resolved by design "
                 f"change ({s.get('resolved_high', 0)} critical/high); "
                 f"{s.get('not_verifiable', 0)} previously open finding(s) are "
                 f"NOT verifiable in the current revision because their inputs "
                 f"are missing — absence is not resolution; "
                 f"{s.get('persisting', 0)} persisting "
                 f"({s.get('persisting_open_high', 0)} critical/high still "
                 f"unresolved); {s.get('field_changes', 0)} finding(s) changed "
                 f"in severity, confidence, quantities, evidence, assumptions, "
                 f"extraction reliability or review status; "
                 f"{s.get('unchanged', 0)} unchanged.")
    lines.append("")
    intro_high = [f for f in delta.get("introduced", [])
                  if _is_high(f.get("severity"), f.get("status"))]
    if intro_high:
        lines.append("### New critical/high issues")
        lines.append("")
        for f in intro_high[:20]:
            lines.append(f"- `{f.get('rule_id')}` @ {f.get('element_id', f.get('element'))}")
        lines.append("")
    res_high = [d for d in delta.get("disappeared_classified", [])
                if d["classification"] == "resolved_by_design_change"
                and _is_high(d.get("severity"), d.get("previous_status"))]
    if res_high:
        lines.append("### Resolved critical/high issues")
        lines.append("")
        for d in res_high[:20]:
            lines.append(f"- `{d['rule_id']}` @ {d['element']} — {d['note']}")
        lines.append("")
    nv = [d for d in delta.get("disappeared_classified", [])
          if d["classification"] == "not_verifiable_missing_current_data"]
    if nv:
        lines.append("### Design information still missing")
        lines.append("")
        for d in nv[:20]:
            lines.append(f"- `{d['rule_id']}` @ {d['element']} — {d['note']}")
        lines.append("")
    if delta.get("field_changes"):
        lines.append("### Changed findings")
        lines.append("")
        for c in delta["field_changes"][:30]:
            moved = "; ".join(f"{k}: {v['from']} → {v['to']}"
                              for k, v in c["changes"].items())
            lines.append(f"- `{c['rule_id']}` @ {c['element']}: {moved}")
        lines.append("")
    return "\n".join(lines)
