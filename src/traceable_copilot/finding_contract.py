"""Per-finding contract hardening (the schema-unification layer).

Two finding-schema generations coexist in the platform: the architectural
engine's rich schema (severity, confidence, evidence, suggested_actions, trace)
and the compact schema of the newer deterministic engines (steel, geotechnical,
capacity, multi-discipline). This module normalises **every** finding at the
service boundary to one superset contract so that downstream consumers — panel,
dashboard, reports, audit — can rely on a single shape:

    rule_id, discipline, element, status, severity, confidence,
    required_inputs, available_inputs, missing_inputs, assumptions,
    calculation (computed quantities), clause_reference (evidence),
    explanation, recommended_action, human_reviewer_required

Hardening rules (all deterministic, no generation involved):

* **Never overwrite** a value an engine already provided — the rich schema's
  own severity/confidence are authoritative for its findings; this layer only
  fills gaps.
* **Severity** derives from status and utilisation: fail at utilisation >= 1.5
  is ``critical``; fail is ``high``; warning ``medium``; info ``low``; pass
  ``none``.
* **Confidence** inherits the ingestion confidence grade of the design model
  (the same signal the specialist reports use), defaulting to ``medium``.
* **Required inputs and assumptions** come from a rule-prefix registry that
  documents what each check family consumed and what it assumed (e.g. STL-LTB:
  C1 = 1.0 uniform-moment lower bound, geometric torsion properties, fork
  supports). For a computed finding the required inputs were by construction
  available (fail-closed engines do not compute without them); the explicit
  missing-information rules are registered as such.
* **human_reviewer_required** is True for every fail or warning and for any
  finding with missing inputs — and the platform-level position stays what it
  always was: no finding, flagged or not, is certification, and nothing here
  replaces a licensed engineer or the authority having jurisdiction.

``validate_finding`` is the enforcement half: the test suite asserts every
finding emitted by a full review satisfies the contract, so a future engine
cannot ship a third schema generation unnoticed.
"""
from __future__ import annotations

from typing import Any

CONTRACT_KEYS = (
    "rule_id", "discipline", "element", "status", "severity", "confidence",
    "required_inputs", "available_inputs", "missing_inputs", "assumptions",
    "explanation", "recommended_action", "human_reviewer_required",
    "finding_type",
)

_STATUSES = {"pass", "warning", "fail", "info"}

# Finding types that claim "not reviewed / conceptual risk / advisory" rather
# than clause compliance or violation. They are OUT of the citation-coverage
# population (they cite governance artifacts — the design basis, the screening
# scope — not code clauses); everything else keeps the hard 1.0 requirement.
NON_CLAUSE_CLAIMING_TYPES = frozenset({
    "not_reviewed_missing_design_basis", "missing_information",
    "requires_review", "conceptual_risk", "advisory"})

_DEMO = "demonstration partial factors and clause values (not legal code)"

# Longest-prefix registry: required inputs + standing assumptions per family.
_RULE_META: dict[str, dict[str, Any]] = {
    "STL-LTB": {
        "required": ["section designation in library", "steel grade",
                     "design moment Med", "unbraced length (Lcr or L)"],
        "assumptions": ["C1 = 1.0 (uniform moment — lower bound for any moment "
                        "gradient)", "geometric torsion properties (thin-walled "
                        "It, conservative; Iw from plate geometry)",
                        "fork end supports, load applied through the shear "
                        "centre", _DEMO],
    },
    "STL-SECTION-UNKNOWN": {
        "required": ["section properties in library"],
        "missing": ["section properties in library"],
        "assumptions": ["member NOT verified — missing information, not a pass"],
    },
    "STL-": {
        "required": ["section designation in library", "steel grade",
                     "design actions (Med/Ved/Ned as applicable)"],
        "assumptions": [_DEMO],
    },
    "GEO-": {
        "required": ["footing geometry and founding depth", "design load",
                     "soil parameters (phi, c, gamma; E for settlement)"],
        "assumptions": ["drained soil parameters as stated on the schedule",
                        _DEMO],
    },
    "TRA-": {
        "required": ["site access, circulation, parking, pedestrian, fire and "
                     "logistics declarations (extended transport schema or "
                     "design basis)"],
        "assumptions": ["site-access screening only — no traffic engineering: "
                        "trip generation, capacity and simulation are not "
                        "performed"],
    },
    "STR-GLOBAL-": {
        "required": ["structural system declaration (or design basis)",
                     "extended structural schema where available (storeys, "
                     "vertical/lateral/transfer elements)"],
        "assumptions": ["conceptual screening only — no global analysis "
                        "performed; indicators are declaration- and "
                        "geometry-proxy based, not stiffness-based"],
    },
    "ST-": {
        "required": ["member geometry", "reinforcement schedule",
                     "design actions", "concrete grade"],
        "assumptions": [_DEMO],
    },
    "COORD-": {
        "required": ["extracted entities of both disciplines involved"],
        "assumptions": ["coordination assessed on extracted geometry only"],
    },
    "": {  # default family (architectural / compliance / layout / QA)
        "required": ["extracted design model entities",
                     "active jurisdiction profile"],
        "assumptions": [],
    },
}


def _meta_for(rule_id: str) -> dict[str, Any]:
    best = ""
    for prefix in _RULE_META:
        if prefix and rule_id.startswith(prefix) and len(prefix) > len(best):
            best = prefix
    return _RULE_META[best]


def _derive_severity(f: dict[str, Any]) -> str:
    status = f.get("status")
    util = (f.get("calculation") or {}).get("utilisation")
    if status == "fail":
        return "critical" if isinstance(util, (int, float)) and util >= 1.5 else "high"
    return {"warning": "medium", "info": "low", "pass": "none"}.get(status, "medium")


def _derive_action(f: dict[str, Any]) -> str:
    rem = f.get("remediation")
    if isinstance(rem, str) and rem.strip():
        return rem.strip()
    if isinstance(rem, dict):
        for key in ("action", "suggestion", "recommendation", "fix", "summary"):
            if isinstance(rem.get(key), str) and rem[key].strip():
                return rem[key].strip()
        owner = rem.get("owner_discipline")
        if owner:
            return (f"Refer to {owner} for resolution"
                    + (f" (estimated effort: {rem['estimated_effort']})."
                       if rem.get("estimated_effort") else "."))
    acts = f.get("suggested_actions")
    if isinstance(acts, list) and acts and isinstance(acts[0], str):
        return acts[0]
    return ("Review against the adopted code edition and National Annex with a "
            "licensed engineer; this finding is demonstration output, not "
            "certification.")


def harden_finding(f: dict[str, Any], ingestion_confidence: str = "medium"
                   ) -> dict[str, Any]:
    """Fill the contract fields a finding lacks; never overwrite engine values."""
    meta = _meta_for(str(f.get("rule_id", "")))
    f.setdefault("discipline", "architectural")
    f.setdefault("severity", _derive_severity(f))
    f.setdefault("confidence", ingestion_confidence or "medium")
    f.setdefault("required_inputs", list(meta.get("required", [])))
    missing = list(meta.get("missing", []))
    f.setdefault("missing_inputs", missing)
    f.setdefault("available_inputs",
                 [x for x in f["required_inputs"] if x not in f["missing_inputs"]])
    f.setdefault("assumptions", list(meta.get("assumptions", [])))
    f.setdefault("recommended_action", _derive_action(f))
    f.setdefault("human_reviewer_required",
                 f.get("status") in ("fail", "warning") or bool(f["missing_inputs"]))
    # The four declared finding categories (design-basis brief): DB findings set
    # theirs explicitly; the rest derive deterministically from status.
    f.setdefault("finding_type", {
        "fail": "non_compliance_against_selected_demo_rule",
        "warning": "potential_issue", "info": "advisory_risk",
        "pass": "verified"}.get(f.get("status"), "advisory_risk"))
    return f


def validate_finding(f: dict[str, Any]) -> list[str]:
    """Return the list of contract violations (empty means compliant)."""
    problems = []
    for k in CONTRACT_KEYS:
        if k not in f:
            problems.append(f"missing key: {k}")
    if f.get("status") not in _STATUSES:
        problems.append(f"bad status: {f.get('status')!r}")
    if not isinstance(f.get("severity"), str) or not f.get("severity"):
        problems.append("severity must be a non-empty string")
    for k in ("required_inputs", "available_inputs", "missing_inputs", "assumptions"):
        if not isinstance(f.get(k), list):
            problems.append(f"{k} must be a list")
    if not isinstance(f.get("human_reviewer_required"), bool):
        problems.append("human_reviewer_required must be a bool")
    if not isinstance(f.get("recommended_action"), str) or not f.get("recommended_action"):
        problems.append("recommended_action must be a non-empty string")
    if not isinstance(f.get("finding_type"), str) or not f.get("finding_type"):
        problems.append("finding_type must be a non-empty string")
    return problems
