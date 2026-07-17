"""Engineering Assumption Register.

Every early-stage review stands on assumptions; a result is only as certain as
the weakest one under it. This register makes them first-class: captured,
classified, linked to the findings they underpin, and allowed to move finding
confidence in exactly one direction — down. **No hidden defaults**: every
demonstration factor, every extraction heuristic, every basis declaration and
every gap the engines bridge is an entry here or it does not exist.

The register is built deterministically from five sources, in order:

1. **Legacy model gaps** (``assumptions.infer_assumptions``) — folded in as
   ``missing-but-required``.
2. **Rule-family demonstration assumptions** (the finding contract's registry:
   C1 = 1.0 for LTB, drained soil parameters, demonstration partial factors) —
   registered as ``default-demo-assumption``, but only for rule families that
   actually emitted findings in this review: no phantom entries.
3. **Ingestion heuristics** (extraction warnings, geometry proxies, scale
   interpretation) — ``extracted-from-drawing`` with the ingestion confidence.
4. **Design-basis declarations** — declared critical items are
   ``user-provided`` (human_confirmed by construction: the user typed them);
   undeclared required items mirror the DB findings as
   ``missing-but-required``.
5. **Engine-specific element assumptions** — steel restraint per beam,
   groundwater and bearing-stratum treatment per foundation set, occupancy and
   room-use inference per plan.

Confidence governance (behaviors 5 and 6 of the brief): an unconfirmed
assumption with low source confidence, or one whose status is ``needs_review``
or ``rejected``, downgrades every linked finding's confidence one grade; a
rejected assumption additionally forces ``human_reviewer_required`` and marks
the finding ``assumption_invalidated`` — but it never changes the finding's
engineering *status*, which belongs to the deterministic engines alone. Human
confirmation removes the downgrade; it never upgrades a finding beyond what
the ingestion grade supports. Certainty can be lost here, never manufactured.

Versioning: entries carry a content-hash ``version`` rather than a wallclock
timestamp — the platform's bit-for-bit replay guarantee forbids clocks in the
review path, and a content version is the auditable equivalent.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from .assumptions import infer_assumptions
from .finding_contract import _RULE_META

_TYPES = ("user-provided", "extracted-from-drawing", "inferred-from-project-data",
          "default-demo-assumption", "missing-but-required", "code/profile-derived")
_STATUSES = ("active", "confirmed", "rejected", "needs_review", "superseded")

# Rule-family → (discipline, impact_if_wrong, severity_if_invalid) for the
# demonstration assumptions folded from the finding contract.
_FAMILY = {
    "STL-LTB": ("steel", "Mb,Rd is invalid: a real moment gradient raises Mcr "
                "(conservative), but different supports or destabilising loads "
                "lower it (unconservative)", "high"),
    "STL-": ("steel", "member resistances shift with the adopted partial factors",
             "medium"),
    "GEO-": ("geotechnical", "bearing/settlement results are invalid for undrained "
             "or layered conditions", "high"),
    "TRA-": ("transportation", "screened declarations are conceptual; traffic "
             "engineering may reach different conclusions", "medium"),
    "STR-GLOBAL-": ("structural_analysis", "screening indicators are proxies; a "
                    "real global analysis may reach different conclusions", "high"),
    "ST-": ("concrete", "section capacities shift with the adopted factors", "medium"),
    "COORD-": ("coordination", "clash conclusions may not hold at detail geometry",
               "low"),
    "": ("architectural", "threshold outcomes shift with the adopted edition", "medium"),
}


def _entry(discipline: str, related: str | None, text: str, a_type: str,
           source: str, source_conf: str, impact: str, checks: list[str],
           severity: str, human_confirmed: bool = False,
           status: str = "active") -> dict[str, Any]:
    assert a_type in _TYPES and status in _STATUSES
    return {"assumption_id": None,  # assigned after deterministic sort
            "discipline": discipline, "related_element": related,
            "assumption_text": text, "assumption_type": a_type,
            "source": source, "source_confidence": source_conf,
            "human_confirmed": human_confirmed,
            "impact_if_wrong": impact, "affected_checks": checks,
            "affected_findings": [], "severity_if_invalid": severity,
            "status": status, "reviewer_notes": "", "version": None}


def build_assumption_register(design: dict[str, Any],
                              findings: list[dict[str, Any]],
                              design_basis: dict[str, Any] | None = None
                              ) -> dict[str, Any]:
    design = design or {}
    basis = design_basis if design_basis is not None else design.get("design_basis") or {}
    ing_conf = str((design.get("ingestion") or {}).get("confidence") or "medium")
    entries: list[dict[str, Any]] = []
    seen: set[tuple] = set()

    def add(e: dict[str, Any]) -> None:
        key = (e["discipline"], e["related_element"], e["assumption_text"])
        if key not in seen:            # behavior: no duplicate assumptions
            seen.add(key)
            entries.append(e)

    # 1) legacy model gaps
    for a in infer_assumptions(design):
        add(_entry("architectural", a.get("element_id"),
                   a["message"], "missing-but-required", "model completeness scan",
                   "high", a.get("impact", ""), [""], "medium",
                   status="needs_review"))

    # 2) rule-family demonstration assumptions — only for families that fired
    fired = {str(f.get("rule_id", "")) for f in findings}
    for prefix, meta in _RULE_META.items():
        if not any(r.startswith(prefix) for r in fired) if prefix else not fired:
            continue
        disc, impact, sev = _FAMILY.get(prefix, _FAMILY[""])
        for text in meta.get("assumptions", []):
            add(_entry(disc, None, text, "default-demo-assumption",
                       f"rule-family registry ({prefix or 'default'})", "high",
                       impact, [prefix], sev))

    # 3) ingestion heuristics
    for w in (design.get("ingestion") or {}).get("warnings", []) or []:
        add(_entry("drawing_extraction", None, str(w), "extracted-from-drawing",
                   "drawing ingestion", ing_conf,
                   "extracted geometry/annotations may misrepresent the design; "
                   "downstream checks inherit the error", [""],
                   "high" if ing_conf == "low" else "medium",
                   status="needs_review" if ing_conf == "low" else "active"))
    for room in design.get("rooms", []) or []:
        if room.get("use"):
            add(_entry("architectural", str(room.get("id")),
                       f"room use '{room['use']}' taken from the drawing label",
                       "extracted-from-drawing", "room label", ing_conf,
                       "occupancy and use-specific rules follow the label",
                       ["OCC-", "EG-", "DIM-"], "medium"))

    # 4) design-basis declarations
    from .design_basis import validate_basis
    bv = validate_basis(basis, design)
    _BASIS_CHECKS = {"occupancy_classification": ["OCC-", "EG-"],
                     "sprinklered_status": ["FIRE-", "EG-"],
                     "structural_system": ["ST-", "STL-"],
                     "load_combinations_defined": ["ST-", "STL-"],
                     "jurisdiction": [""], "building_code_family": [""],
                     "building_code_year": [""]}
    for field, checks in _BASIS_CHECKS.items():
        val = basis.get(field)
        if val not in (None, "", [], {}):
            add(_entry("qa_qc", None,
                       f"design-basis declaration: {field.replace('_', ' ')} = {val}",
                       "user-provided", "design basis of review", "high",
                       "declared basis drives applicability and thresholds",
                       checks, "high", human_confirmed=True, status="confirmed"))
    for field in bv["missing_critical"]:
        add(_entry("qa_qc", None,
                   f"required design-basis item undeclared: {field.replace('_', ' ')}",
                   "missing-but-required", "design basis of review", "high",
                   "checks presupposing this item are limited in validity",
                   _BASIS_CHECKS.get(field, [""]), "high", status="needs_review"))
    if not basis.get("transportation_standard") and not basis.get("site_access_type"):
        add(_entry("transportation", None,
                   "transportation access category not declared — the TRA-* "
                   "screening can only check what is declared", "missing-but-required",
                   "design basis of review", "high",
                   "site-access conclusions cannot be drawn at all", [],
                   "medium", status="needs_review"))

    # 5) engine-specific element assumptions
    for m in design.get("steel_members", []) or []:
        if m.get("type") != "steel_beam":
            continue
        mid = str(m.get("id"))
        if m.get("laterally_restrained"):
            add(_entry("steel", mid, "beam declared fully laterally restrained "
                       "(LTB check not required)", "extracted-from-drawing",
                       "drawing restraint callout", ing_conf,
                       "if restraint is not actually continuous, plain bending "
                       "is unconservative and LTB governs", ["STL-BENDING"],
                       "high"))
        elif m.get("Lcr_mm") or m.get("L_mm"):
            add(_entry("steel", mid, "unbraced length taken from the drawing "
                       "callout; fork supports and load through the shear centre "
                       "assumed for Mcr", "extracted-from-drawing",
                       "drawing length callout", ing_conf,
                       "different support or load conditions change Mcr",
                       ["STL-LTB"], "high"))
        else:
            add(_entry("steel", mid, "neither restraint nor unbraced length "
                       "stated — LTB not verifiable", "missing-but-required",
                       "steel schedule", "high",
                       "the member may be LTB-critical and unverified",
                       ["STL-"], "high", status="needs_review"))
    if design.get("foundations"):
        add(_entry("geotechnical", None, "footings founded on a uniform bearing "
                   "stratum matching the scheduled soil parameters",
                   "default-demo-assumption", "geotechnical engine", "medium",
                   "layered or variable strata invalidate bearing and settlement "
                   "results", ["GEO-"], "high"))
        gw_stated = any((f.get("soil") or {}).get("groundwater_depth_m") is not None
                        for f in design["foundations"])
        if not gw_stated:
            add(_entry("geotechnical", None, "groundwater not considered — no "
                       "groundwater depth stated on the schedule",
                       "missing-but-required", "foundation schedule", "high",
                       "high groundwater reduces effective stress and bearing "
                       "resistance", ["GEO-"], "high", status="needs_review"))

    # 6) extraction ledger: low/unknown-confidence unconfirmed objects are
    # themselves assumptions — the engines assumed the extraction is right.
    for rec in (design.get("_extraction_ledger") or {}).get("records", []):
        if rec["human_confirmed"] in ("yes", "modified"):
            continue
        if rec["extraction_confidence"] not in ("low", "unknown"):
            continue
        otype, _, oid = rec["object_id"].partition(":")
        add(_entry("drawing_extraction", oid,
                   f"{otype} {oid} extracted at {rec['extraction_confidence']} "
                   f"confidence ({'; '.join(rec['extraction_warnings']) or 'no detail'})"
                   f" — checks treat it as correct",
                   "extracted-from-drawing", rec["extraction_method"],
                   rec["extraction_confidence"],
                   "the affected checks reviewed a value that may not be what "
                   "the drawing says",
                   list(rec["affects_checks"]), "high", status="needs_review"))

    # deterministic identity + content version
    entries.sort(key=lambda e: (e["discipline"], str(e["related_element"]),
                                e["assumption_text"]))
    for i, e in enumerate(entries, 1):
        e["assumption_id"] = f"ASM-{i:03d}"
    version = hashlib.sha256(json.dumps(
        [(e["discipline"], e["related_element"], e["assumption_text"],
          e["assumption_type"]) for e in entries]).encode()).hexdigest()[:16]
    for e in entries:
        e["version"] = version
    return {"entries": entries, "version": version}


# ------------------------------------------------------------------ helpers
def register_assumption(register: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Engine-facing hook: attach an assumption at review time (deduplicated)."""
    e = _entry(**kwargs)
    key = (e["discipline"], e["related_element"], e["assumption_text"])
    for existing in register["entries"]:
        if (existing["discipline"], existing["related_element"],
                existing["assumption_text"]) == key:
            return existing
    e["assumption_id"] = f"ASM-{len(register['entries']) + 1:03d}"
    e["version"] = register.get("version")
    register["entries"].append(e)
    return e


def get_assumptions_for_element(register: dict[str, Any],
                                element_id: str) -> list[dict[str, Any]]:
    return [e for e in register["entries"]
            if e["related_element"] == str(element_id)]


def _linked(entry: dict[str, Any], finding: dict[str, Any]) -> bool:
    """Per-finding linking requires a CONCRETE rule-family match (plus element
    match when the entry is element-scoped). Project-wide entries — basis gaps,
    model-completeness gaps, ingestion caveats with no rule family — stay at
    register level: they are reported and counted, but they do not link to (or
    downgrade) every finding individually. The design basis already dampens
    specialist confidence for those; double-penalising each finding would turn
    every review uniformly low-confidence and destroy the signal."""
    prefixes = [p for p in entry["affected_checks"] if p]
    if not prefixes:
        return False
    rid = str(finding.get("rule_id", ""))
    if not any(rid.startswith(p) for p in prefixes):
        return False
    if entry["related_element"] is not None:
        return entry["related_element"] == str((finding.get("element") or {}).get("id", ""))
    return True


def get_assumptions_for_finding(register: dict[str, Any],
                                finding: dict[str, Any]) -> list[dict[str, Any]]:
    return [e for e in register["entries"] if _linked(e, finding)]


_GRADE_DOWN = {"high": "medium", "medium": "low", "low": "low"}


def downgrade_confidence_for_unconfirmed_assumptions(
        finding: dict[str, Any], register: dict[str, Any]) -> dict[str, Any]:
    """Behaviors 4–6: link, downgrade on weak/contested assumptions, never
    upgrade, never touch engineering status."""
    linked = get_assumptions_for_finding(register, finding)
    finding["assumption_ids"] = [e["assumption_id"] for e in linked]
    for e in linked:
        e["affected_findings"].append(finding.get("finding_id"))
    if any(e["status"] == "rejected" for e in linked):
        finding["confidence"] = "low"
        finding["human_reviewer_required"] = True
        finding["assumption_invalidated"] = True
        return finding
    weak = [e for e in linked if not e["human_confirmed"]
            and (e["source_confidence"] == "low" or e["status"] == "needs_review")]
    if weak and isinstance(finding.get("confidence"), str):
        finding["confidence"] = _GRADE_DOWN.get(finding["confidence"],
                                                finding["confidence"])
    return finding


def apply_overrides(register: dict[str, Any],
                    overrides: dict[str, dict[str, Any]] | None) -> None:
    """Human review actions (confirm / reject / note) keyed by assumption_id.
    Only governance fields may be overridden — never the assumption content."""
    for aid, patch in (overrides or {}).items():
        for e in register["entries"]:
            if e["assumption_id"] == aid:
                if "human_confirmed" in patch:
                    e["human_confirmed"] = bool(patch["human_confirmed"])
                    if e["human_confirmed"] and e["status"] == "active":
                        e["status"] = "confirmed"
                if patch.get("status") in _STATUSES:
                    e["status"] = patch["status"]
                if "reviewer_notes" in patch:
                    e["reviewer_notes"] = str(patch["reviewer_notes"])


def register_rollup(register: dict[str, Any]) -> dict[str, Any]:
    es = register["entries"]
    high_risk = [e for e in es if e["severity_if_invalid"] == "high"
                 and not e["human_confirmed"] and e["status"] != "rejected"]
    return {"total": len(es),
            "unresolved": sum(1 for e in es if e["status"] in
                              ("active", "needs_review") and not e["human_confirmed"]),
            "rejected": sum(1 for e in es if e["status"] == "rejected"),
            "high_risk_unconfirmed": [e["assumption_id"] for e in high_risk],
            "by_type": {t: sum(1 for e in es if e["assumption_type"] == t)
                        for t in _TYPES},
            "version": register["version"]}
