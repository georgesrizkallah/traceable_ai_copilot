"""Multi-specialist review panel with Lead Reviewer consolidation.

This module organises the platform's deterministic engines into the structure of an
independent design check as a consultancy performs one: a panel of *specialist
reviewers*, each with a declared scope, checklist, required inputs and known failure
modes, followed by a *Lead Reviewer* that synthesises — and only synthesises.

Design decisions, stated plainly:

* **Specialists are deterministic adapters, not chat agents.** Each specialist is a
  pure function over the review findings and the design model. Two properties follow
  by construction: reviews are reproducible (the platform's core guarantee is
  inherited, not re-argued), and specialists are trivially parallel — none reads
  another's output.

* **Overlap is prevented by an ownership map, not by convention.** Every finding
  family (rule-id prefix) is owned by exactly one specialist; a test asserts the map
  is exclusive and total (a QA/QC catch-all guarantees totality). Where the classical
  scopes overlap (punching sits in both foundation and concrete practice; cover is
  both detailing and durability), the split is made explicit here and documented in
  each scope string.

* **Interfaces are questions, not resolutions.** A specialist that sees a
  cross-disciplinary implication records a question for the panel; the Lead pairs
  questions and findings into interaction entries. Specialists never resolve issues
  outside their scope.

* **Missing information is a first-class output.** Each specialist probes the design
  for the inputs its scope requires and reports absences with a severity, per the
  principle "never assume the design is correct" — silence is never treated as
  compliance.

* **The Steel Reviewer is real, with a declared honesty boundary.** An EN 1993
  engine backs it (section classification, bending, shear, flexural buckling, N+M
  interaction, bolt and weld checks). Lateral-torsional buckling is verified only
  where restraint is stated on the schedule; an unrestrained beam is reported as
  missing information at High severity, never silently passed. An honest "not
  verified" is a reviewable claim; a silent pass is not.

* **The Lead does not re-review.** ``lead_consolidate`` receives only the specialist
  reports — not the design, not the raw findings list — so a second independent
  review is impossible by signature, and a test asserts the Lead introduces no
  finding ids of its own.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

# --------------------------------------------------------------------------- helpers
_SEVERITY_RANK = {"fail": 0, "warning": 1, "info": 2, "pass": 3}
_SEVERITY_LABEL = {"fail": "High", "warning": "Medium", "info": "Low", "pass": "—"}


def _owned(findings: list[dict[str, Any]], prefixes: tuple[str, ...],
           exact: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    out = []
    for f in findings:
        rid = str(f.get("rule_id", ""))
        if rid in exact or any(rid.startswith(p) for p in prefixes):
            out.append(f)
    return out


def _confidence(design: dict[str, Any], complete: bool,
                basis_fields: tuple[str, ...] = ()) -> str:
    """Ingestion grade, floored to low on incomplete inputs, and dampened one
    grade when the specialist's own design-basis items are undeclared — a
    reviewer whose code family or geotechnical approach is unstated cannot
    honestly report full confidence (design basis module)."""
    ing = (design.get("ingestion") or {}).get("confidence", "high")
    if not complete:
        return "low"
    grade = {"high": "high", "medium": "medium", "low": "low"}.get(str(ing), "medium")
    if basis_fields:
        basis = design.get("design_basis") or {}
        def _dec(v):
            return not (v is None or (isinstance(v, str) and not v.strip()))
        if any(not _dec(basis.get(f)) for f in basis_fields):
            grade = {"high": "medium", "medium": "low", "low": "low"}[grade]
    return grade


def _report(name: str, scope: str, checklist: list[str], inputs_required: list[str],
            failure_modes: list[str], findings: list[dict[str, Any]],
            info_available: list[str], info_missing: list[dict[str, str]],
            questions: list[str], assumptions: list[str], confidence: str) -> dict[str, Any]:
    """The shared reporting format every specialist emits. Per-finding severity,
    rationale, consequences, recommended actions and code references travel inside
    each finding (status / explanation / remediation / clause_reference)."""
    return {
        "specialist": name,
        "scope_reviewed": scope,
        "checklist": checklist,
        "inputs_required": inputs_required,
        "failure_modes_detected": failure_modes,
        "information_available": info_available,
        "information_missing": info_missing,          # [{item, severity, note}]
        "findings": findings,
        "questions_for_other_reviewers": questions,
        "assumptions": assumptions,
        "confidence": confidence,
        "counts": {s: sum(1 for f in findings if f.get("status") == s)
                   for s in ("fail", "warning", "pass", "info")},
    }


# --------------------------------------------------------------------------- specialists
def _geotechnical(findings, design):
    owned = _owned(findings, ("GEO-",))
    founds = design.get("foundations") or []
    avail, missing, questions, assumptions = [], [], [], []
    complete = True
    if founds:
        avail.append(f"{len(founds)} foundation(s) with base geometry and loads")
        for f in founds:
            soil = f.get("soil") or {}
            fid = f.get("id", "?")
            for key, label in (("phi_deg", "friction angle"), ("gamma_kN_m3", "unit weight")):
                if key not in soil:
                    complete = False
                    missing.append({"item": f"{label} for footing {fid}",
                                    "severity": "High",
                                    "note": "bearing resistance cannot be verified without it"})
            if "E_mpa" not in soil:
                complete = False
                missing.append({"item": f"soil stiffness (E) for footing {fid}",
                                "severity": "Medium",
                                "note": "settlement not verifiable; check skipped, not passed"})
        missing.append({"item": "groundwater level", "severity": "Medium",
                        "note": "not stated on the drawing; drained parameters assumed"})
        assumptions.append("Drained conditions and level ground assumed; no ground "
                           "investigation report is attached to the model.")
        missing.append({"item": "ground investigation report (boreholes / SPT / CPT)",
                        "severity": "Medium",
                        "note": "soil parameters are taken from the schedule as stated, "
                                "unverified against investigation data"})
        questions.append("To Foundation: confirm footing loads include superstructure "
                         "load combinations, not characteristic values only.")
    else:
        missing.append({"item": "foundation and soil data", "severity": "Medium",
                        "note": "no foundations in the model; geotechnical scope not exercised"})
        complete = False
    return _report(
        "Geotechnical Reviewer",
        "Ground model adequacy and soil-side resistances: bearing capacity, sliding, "
        "settlement (EN 1997). Owns GEO-* findings. Foundation element presence and "
        "detailing belong to the Foundation Reviewer.",
        ["soil parameters stated and plausible", "bearing utilisation", "sliding utilisation",
         "settlement vs serviceability limit", "groundwater stated", "investigation data present"],
        ["foundations[] with soil {phi, c, gamma, E}", "footing geometry and loads"],
        ["bearing exceedance", "excessive settlement", "sliding", "missing soil parameters",
         "unstated groundwater"],
        owned, avail, missing, questions, assumptions,
        _confidence(design, complete and bool(founds),
                    ("geotechnical_report_available", "geotechnical_design_approach")))


def _structural_analysis(findings, design):
    owned = _owned(findings, ("STR-GLOBAL-",), exact=("ST-COLUMN-SLENDER",))
    members = design.get("members") or []
    avail, missing, questions = [], [], []
    if members:
        avail.append(f"{len(members)} structural member(s) with sections and reinforcement")
        no_actions = [m.get("id", "?") for m in members if not m.get("actions")]
        if no_actions:
            missing.append({"item": f"design actions for member(s) {', '.join(no_actions)}",
                            "severity": "High",
                            "note": "capacity cannot be verified for these members — "
                                    "missing load cases, not passing ones"})
        if not any("N" in str(k) for m in members for k in (m.get("actions") or {})):
            missing.append({"item": "axial load cases on vertical members", "severity": "Medium",
                            "note": "no Ned found on any member; load path down to "
                                    "foundations cannot be traced"})
        missing.append({"item": "global analysis model / load combinations statement",
                        "severity": "Medium",
                        "note": "member actions are reviewed as stated; combination factors "
                                "and stability system are not in the model"})
        questions.append("To Geotechnical: are foundation loads consistent with the member "
                         "axial actions stated on the schedule?")
    else:
        missing.append({"item": "structural members", "severity": "Medium",
                        "note": "no members in the model; analysis scope not exercised"})
    return _report(
        "Structural Analysis Reviewer",
        "Global behaviour and analysis consistency at schedule level: presence and "
        "coherence of design actions (load cases), second-order susceptibility "
        "(slenderness). Owns ST-COLUMN-SLENDER. Section capacity belongs to the "
        "Concrete Reviewer.",
        ["every member carries design actions", "axial load path traceable",
         "slenderness / second-order flags", "combinations stated"],
        ["members[] with actions {Med, Ved, Ned}"],
        ["members without load cases", "untraceable load path", "slender columns"],
        owned, avail, missing, questions, [],
        _confidence(design, bool(members),
                    ("risk_category", "load_combinations_defined")))


def _foundation(findings, design):
    # owns presence/geometry probes; soil-side resistances are geotech-owned and
    # referenced here as interfaces rather than duplicated.
    members = design.get("members") or []
    founds = design.get("foundations") or []
    verticals = [m for m in members if m.get("type") in ("column", "wall")]
    avail, missing, questions = [], [], []
    if founds:
        avail.append(f"{len(founds)} footing(s) with geometry")
        for f in founds:
            if "depth_m" not in f:
                missing.append({"item": f"founding depth for {f.get('id','?')}",
                                "severity": "Medium", "note": "overburden term unverifiable"})
    if verticals and not founds:
        missing.append({"item": f"foundations for {len(verticals)} vertical member(s) "
                                f"({', '.join(m.get('id','?') for m in verticals)})",
                        "severity": "High",
                        "note": "columns/walls exist with no foundation in the model — "
                                "either undrawn or unscheduled"})
    geo = _owned(findings, ("GEO-",))
    worst = sorted(geo, key=lambda f: _SEVERITY_RANK.get(f.get("status"), 9))[:1]
    if worst and worst[0].get("status") == "fail":
        questions.append(f"To Geotechnical: {worst[0].get('rule_id')} fails on "
                         f"{worst[0].get('element',{}).get('id','?')} — advise whether base "
                         f"enlargement or ground improvement is preferred before resizing.")
    return _report(
        "Foundation Reviewer",
        "Foundation completeness and geometry: every vertical member founded, footing "
        "geometry and depth stated. Interfaces with Geotechnical (soil resistances, "
        "GEO-*) and Concrete (structural punching, ST-PUNCHING) without owning them.",
        ["every column/wall has a foundation", "footing geometry complete",
         "founding depth stated", "geotech utilisations reviewed via interface"],
        ["members[] (verticals)", "foundations[]"],
        ["unfounded vertical members", "incomplete footing geometry"],
        [], avail, missing, questions, [],
        _confidence(design, not (verticals and not founds)))


def _concrete(findings, design):
    owned = _owned(findings, ("ST-ANCHOR", "ST-LAP"),
                   exact=("ST-FLEXURE-ULS", "ST-SHEAR-ULS", "ST-COLUMN-AXIAL",
                          "ST-PUNCHING", "ST-RHO-MIN", "ST-RHO-MAX",
                          "ST-BAR-SPACING-MAX"))
    members = design.get("members") or []
    conc = (design.get("project") or {}).get("concrete") or {}
    avail, missing = [], []
    if members:
        avail.append(f"{len(members)} member(s) with reinforcement schedules "
                     "(layers, bar count/diameter, links, cover)")
    if conc.get("fck_mpa"):
        avail.append(f"concrete grade stated (fck = {conc['fck_mpa']} MPa)")
    else:
        missing.append({"item": "concrete grade note (e.g. C30/37)", "severity": "High",
                        "note": "capacity checks fall back to defaults; results indicative only"})
    return _report(
        "Concrete Reviewer",
        "Reinforced-concrete section capacity and reinforcement provision: flexure, "
        "shear, compression, structural punching, reinforcement ratios, crack-control "
        "bar spacing (max), anchorage and laps where scheduled. Congestion-side "
        "spacing (min) and layer fit belong to Constructability; exposure-driven "
        "cover and long-term serviceability to Serviceability & Durability.",
        ["flexural utilisation", "shear utilisation with links", "compression",
         "punching", "rho min/max", "spacing max (crack control)", "anchorage/laps"],
        ["members[] with reinforcement + actions", "project.concrete.fck_mpa"],
        ["capacity exceedance", "non-yielding (over-reinforced) sections",
         "under/over-reinforcement", "missing concrete grade"],
        owned, avail, missing, [], [],
        _confidence(design, bool(conc.get("fck_mpa")), ("concrete_code",)))


def _steel(findings, design):
    owned = _owned(findings, ("STL-",))
    steel_members = design.get("steel_members") or []
    conns = design.get("connections") or []
    avail, missing, questions = [], [], []
    if steel_members:
        avail.append(f"{len(steel_members)} steel member(s) with sections, grades and actions")
        # LTB honesty boundary: an unrestrained beam with a stated unbraced length
        # is verified (STL-LTB); one with neither restraint nor length cannot have
        # Mcr computed and is flagged, never silently passed.
        for m in steel_members:
            if (m.get("type") == "steel_beam" and not m.get("laterally_restrained")
                    and not (m.get("Lcr_mm") or m.get("L_mm"))):
                missing.append({"item": f"lateral restraint statement or unbraced "
                                        f"length for {m.get('id','?')}",
                                "severity": "High",
                                "note": "lateral-torsional buckling NOT verified — "
                                        "Mcr cannot be computed without an unbraced "
                                        "length, and plain bending alone is "
                                        "unconservative for an unrestrained beam"})
        missing.append({"item": "fire protection specification for steelwork",
                        "severity": "Medium",
                        "note": "not stated on the schedule; fire resistance unverified"})
        missing.append({"item": "corrosion protection specification",
                        "severity": "Low",
                        "note": "not stated; exposure-appropriate coating to be confirmed"})
        questions.append("To Drawing & Coordination: confirm steel-to-concrete interfaces "
                         "(base plates, embeds) are shown and coordinated.")
    if conns:
        avail.append(f"{len(conns)} connection group(s) (bolts / welds) with demands")
    if not steel_members and not conns:
        missing.append({"item": "steel schedule", "severity": "Low",
                        "note": "no steel members in the model; scope not exercised"})
    return _report(
        "Steel Reviewer",
        "Steel members and connections to EN 1993: cross-section classification, "
        "bending, shear, minor-axis flexural buckling, lateral-torsional buckling "
        "(6.3.2.2 general method, C1 = 1.0 conservative, geometric torsion "
        "properties) for unrestrained beams with a stated unbraced length, "
        "conservative N+M interaction, bolt shear and fillet-weld resistance. "
        "Honesty boundary: a beam with neither restraint nor unbraced length is "
        "reported as missing information, never passed. Owns STL-* findings.",
        ["section class 1/2 for plastic checks", "bending utilisation",
         "shear utilisation", "flexural buckling", "LTB where unbraced length "
         "stated", "N+M interaction", "bolt group shear", "weld resistance",
         "restraint or length stated", "fire and corrosion protection stated"],
        ["steel_members[] with section, grade, lengths, actions", "connections[]"],
        ["capacity exceedance", "LTB governing an unrestrained beam",
         "class 3/4 sections in plastic checks",
         "beams with neither restraint nor length (LTB unverifiable)",
         "under-strength connections", "unknown sections"],
        owned, avail, missing, questions, [],
        _confidence(design, bool(steel_members or conns), ("steel_code",)) if (steel_members or conns) else "n/a")


def _serviceability(findings, design):
    owned = _owned(findings, ("WR-",),
                   exact=("ST-DEFLECTION-SD", "ST-SPAN-DEPTH", "ST-COVER-EXPOSURE"))
    missing = [{"item": "exposure class statement", "severity": "Medium",
                "note": "cover-for-exposure is checked against the profile default "
                        "when the drawing states no class"}] \
        if design.get("members") else []
    return _report(
        "Serviceability & Durability Reviewer",
        "Long-term performance: deflection (explicit and span/depth), crack width, "
        "exposure-driven cover, water-retaining provisions (WR-*: crack control, "
        "waterstops, minimum thickness). Strength-side checks belong to Concrete.",
        ["deflection", "span/depth control", "crack width", "cover vs exposure",
         "waterstop provision", "water-retaining wall thickness"],
        ["members[] with spans and reinforcement", "exposure class"],
        ["excessive deflection", "crack width exceedance", "insufficient durability cover",
         "missing waterstops"],
        owned, [], missing, [], [],
        _confidence(design, True))


def _constructability(findings, design):
    owned = _owned(findings, (), exact=("ST-BAR-SPACING-MIN", "ST-LAYERS-FIT"))
    return _report(
        "Constructability Reviewer",
        "Buildability of the reinforcement as scheduled: congestion (minimum clear "
        "spacing for placing and compaction) and physical layer fit within the "
        "section. Sequencing, temporary works and access are not modelled in this "
        "build and are reported as out of scope rather than silently passed.",
        ["min clear bar spacing (congestion)", "reinforcement layers fit in section"],
        ["members[] with reinforcement geometry"],
        ["congested reinforcement", "bars that cannot physically fit"],
        owned, [],
        [{"item": "sequencing / temporary works / access information", "severity": "Low",
          "note": "not present in the model; constructability review limited to "
                  "reinforcement buildability"}],
        [], [], _confidence(design, True))


def _coordination(findings, design):
    owned = _owned(findings, ("COORD-", "LAY-"))
    warnings = ((design.get("ingestion") or {}).get("warnings")) or []
    missing = [{"item": f"drawing extraction warning: {w}", "severity": "Low",
                "note": "flagged by the ingestion layer"} for w in warnings[:8]]
    return _report(
        "Drawing & Coordination Reviewer",
        "Cross-discipline geometric and layout consistency: coordination clashes "
        "(COORD-*), layout coherence (LAY-*), and drawing-extraction warnings "
        "(unlabelled rooms, ambiguous geometry). Discipline-internal compliance "
        "belongs to the discipline reviewers.",
        ["door/egress coordination", "duct/fire-damper", "equipment loads on structure",
         "sprinkler/water supply", "layout consistency", "extraction warnings"],
        ["coordination matrix inputs across disciplines", "ingestion warnings"],
        ["clashes", "uncoordinated openings/equipment", "layout inconsistency"],
        owned, [], missing, [], [], _confidence(design, True))


def _qa_qc(findings, design, unowned):
    owned = _owned(findings, ("DATA-", "DRW-", "IDS-")) + unowned
    missing = []
    if design.get("members") and not (design.get("project") or {}).get("steel"):
        missing.append({"item": "reinforcement steel grade note (e.g. B500B)",
                        "severity": "Low",
                        "note": "fyk defaulted; state it on the general notes"})
    return _report(
        "QA/QC Reviewer",
        "Documentation completeness and internal consistency: missing fields, "
        "unrecognised uses, unit statements, and custody of any finding no other "
        "specialist owns (the panel's totality guarantee).",
        ["required fields present", "uses recognised", "units stated",
         "no orphaned findings"],
        ["the full design model"],
        ["missing data fields", "unrecognised room uses", "orphaned findings"],
        owned, [], missing, [], [], _confidence(design, True))


# --------------------------------------------------------------------------- panel
_OWNERSHIP: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    # (specialist key, prefixes, exact ids) — order defines first-match priority
    ("geotechnical", ("GEO-",), ()),
    ("steel", ("STL-",), ()),
    ("structural_analysis", ("STR-GLOBAL-", ), ("ST-COLUMN-SLENDER",)),
    ("concrete", ("ST-ANCHOR", "ST-LAP"),
     ("ST-FLEXURE-ULS", "ST-SHEAR-ULS", "ST-COLUMN-AXIAL", "ST-PUNCHING",
      "ST-RHO-MIN", "ST-RHO-MAX", "ST-BAR-SPACING-MAX")),
    ("serviceability", ("WR-",), ("ST-DEFLECTION-SD", "ST-SPAN-DEPTH", "ST-COVER-EXPOSURE")),
    ("constructability", (), ("ST-BAR-SPACING-MIN", "ST-LAYERS-FIT")),
    ("coordination", ("COORD-", "LAY-"), ()),
    ("building_compliance", ("CPK-", "TRA-", "EG-", "DIM-", "ZONE-", "OCC-", "FIRE-", "ACC-",
                             "MEP-", "PLUMB-", "ENV-"), ()),
    ("drawing_extraction", ("DRW-", "IDS-"), ()),
    ("qa_qc", ("DATA-", "DB-"), ()),
]


def owner_of(rule_id: str) -> str:
    for key, prefixes, exact in _OWNERSHIP:
        if rule_id in exact or any(rule_id.startswith(p) for p in prefixes):
            return key
    return "qa_qc"


def _building_compliance(findings, design):
    owned = _owned(findings, ("CPK-", "TRA-", "EG-", "DIM-", "ZONE-", "OCC-", "FIRE-", "ACC-",
                              "MEP-", "PLUMB-", "ENV-"))
    rooms = design.get("rooms") or []
    return _report(
        "Building Compliance & Services Reviewer",
        "Architectural code compliance and building services on the extracted plan: "
        "egress, dimensions, occupancy, zoning/setbacks, fire provision, "
        "accessibility, MEP, plumbing and environmental thresholds under the active "
        "code profile.",
        ["egress widths/counts/travel", "room dimensions", "occupancy", "setbacks",
         "fire provision", "accessibility", "ventilation/electrical", "fixtures",
         "daylight/energy"],
        ["rooms[], doors[], site data from the extracted plan"],
        ["non-compliant egress", "undersized rooms", "missing fire provision",
         "inaccessible routes"],
        owned,
        [f"{len(rooms)} room(s) extracted from the plan"] if rooms else [],
        [] if rooms else [{"item": "architectural plan content", "severity": "Low",
                           "note": "no rooms in the model; scope not exercised"}],
        [], [], _confidence(design, True))


def run_panel(review: dict[str, Any]) -> dict[str, Any]:
    """Run every specialist over a completed review. Specialists are independent pure
    functions; they execute in parallel and none reads another's report."""
    findings = review.get("findings", [])
    design = review.get("design", {}) or {}
    scope = review.get("scope_matrix") or {}
    extraction = (review.get("summary") or {}).get("extraction") or {}
    workflow = (review.get("summary") or {}).get("review_workflow") or {}
    revision = (review.get("summary") or {}).get("revision_delta") or {}
    scope_brief = {
        "counts": scope.get("counts", {}),
        "selected_but_not_reviewable": scope.get("selected_but_not_reviewable", []),
        "excluded_or_roadmap": [x["discipline"] for x in scope.get("rows", [])
                                if x["review_status"] in ("roadmap",
                                                           "excluded (deselected)")],
        "partial": [x["discipline"] for x in scope.get("rows", [])
                    if x["review_status"] == "partially included"],
    }

    # findings that fall to QA/QC only via the catch-all (not by DATA- ownership):
    # explicit custody so the panel's totality guarantee is visible and testable.
    unowned = [f for f in findings
               if owner_of(str(f.get("rule_id", ""))) == "qa_qc"
               and not str(f.get("rule_id", "")).startswith("DATA-")]

    tasks: dict[str, Callable[[], dict[str, Any]]] = {
        "geotechnical": lambda: _geotechnical(findings, design),
        "structural_analysis": lambda: _structural_analysis(findings, design),
        "foundation": lambda: _foundation(findings, design),
        "concrete": lambda: _concrete(findings, design),
        "steel": lambda: _steel(findings, design),
        "serviceability": lambda: _serviceability(findings, design),
        "constructability": lambda: _constructability(findings, design),
        "coordination": lambda: _coordination(findings, design),
        "building_compliance": lambda: _building_compliance(findings, design),
        "qa_qc": lambda: _qa_qc(findings, design, unowned),
    }
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        futures = {k: pool.submit(fn) for k, fn in tasks.items()}
        reports = {k: fut.result() for k, fut in futures.items()}
    return {"specialist_reports": reports,
            "scope": scope_brief,
            "extraction": {k: extraction.get(k) for k in
                           ("high_severity_on_unconfirmed", "needs_confirmation",
                            "rejected")},
            "workflow": {k: workflow.get(k) for k in
                         ("generated", "accepted", "final",
                          "open_high_severity")},
            "revision": revision,
            "panel_manifest": [r["specialist"] for r in reports.values()]}


# --------------------------------------------------------------------------- lead
_INTERACTIONS = [
    # (name, condition over consolidated state, narrative)
    ("settlement-serviceability",
     lambda s: any(f["rule_id"] == "GEO-SETTLEMENT" and f["status"] == "fail"
                   for f in s) and any(f["rule_id"] in ("WR-CRACK-WIDTH", "ST-DEFLECTION-SD")
                                       for f in s),
     "Predicted settlement exceeds the serviceability limit while the superstructure "
     "carries deflection/crack-sensitive elements: differential movement will "
     "aggravate cracking. Geotechnical and Serviceability findings must be resolved "
     "together, not independently."),
    ("bearing-superstructure",
     lambda s: any(f["rule_id"] == "GEO-BEARING" and f["status"] == "fail" for f in s)
     and any(f["rule_id"] in ("ST-COLUMN-AXIAL", "ST-FLEXURE-ULS") for f in s),
     "A bearing failure sits beneath members whose own capacity is being verified: "
     "resizing the footing changes the load path assumptions the structural checks "
     "rely on. Sequence: resolve bearing first, then re-confirm member actions."),
    ("coordination-lifesafety",
     lambda s: any(f["rule_id"].startswith("COORD-") and f["status"] in ("fail", "warning")
                   for f in s)
     and any(f["rule_id"].startswith(("FIRE-", "EG-")) for f in s),
     "Coordination clashes coexist with life-safety findings: resolving geometry "
     "clashes may invalidate egress/fire results. Re-run compliance after "
     "coordination changes."),
]


def _revision_caveat(rev: dict[str, Any]) -> str:
    """Revision context, stated plainly — including the finding class that must
    never be read as progress: previously open items whose inputs vanished."""
    if not rev:
        return ""
    parts = [f"versus the previous revision: {rev.get('introduced', 0)} new "
             f"finding(s) ({rev.get('new_high', 0)} critical/high), "
             f"{rev.get('resolved_by_design_change', 0)} resolved by design "
             f"change, {rev.get('persisting_open_high', 0)} critical/high "
             f"still open"]
    if rev.get("not_verifiable"):
        parts.append(f"{rev['not_verifiable']} previously open finding(s) are "
                     f"NOT verifiable in this revision because their inputs "
                     f"are missing — absence is not resolution")
    return "Revision delta: " + "; ".join(parts) + ". "


def _workflow_caveat(wf: dict[str, Any]) -> str:
    """Generated versus reviewer-accepted, stated plainly: the machine count
    is not the accepted count, and open high-severity items are named."""
    if not wf or not wf.get("generated"):
        return ""
    parts = [f"{wf['generated']} finding(s) generated, "
             f"{wf.get('accepted', 0)} human-accepted, "
             f"{wf.get('final', 0)} finalised (resolved/closed/rejected)"]
    if wf.get("open_high_severity"):
        parts.append(f"{wf['open_high_severity']} high-severity finding(s) "
                     f"remain OPEN awaiting reviewer decision")
    return ("Review workflow: " + "; ".join(parts)
            + ". No finding is final until a human reviewer accepts or "
              "resolves it. ")


def _extraction_caveat(ex: dict[str, Any]) -> str:
    """Trust caveat: when critical findings ride on unconfirmed extraction, the
    Lead says so — reviewing the extracted model is not reviewing the design."""
    n = ex.get("high_severity_on_unconfirmed") or 0
    rej = ex.get("rejected") or 0
    parts = []
    if n >= 3:
        parts.append(f"{n} high-severity finding(s) rely on machine-extracted, "
                     f"human-unconfirmed inputs — confirm the extraction "
                     f"(Extraction Review) before professional reliance")
    if rej:
        parts.append(f"{rej} extracted object(s) were rejected by review; "
                     f"dependent findings are invalidated pending correction")
    return ("Extraction: " + ". ".join(parts) + ". ") if parts else ""


def _scope_caveat(scope: dict[str, Any]) -> str:
    """Coverage caveat for the executive summary — governance metadata carried on
    the panel, never a finding: the Lead references coverage, it does not review."""
    if not scope:
        return ""
    parts = []
    if scope.get("selected_but_not_reviewable"):
        parts.append("Selected but NOT reviewable in this run: "
                     + ", ".join(scope["selected_but_not_reviewable"]))
    if scope.get("excluded_or_roadmap"):
        parts.append("Outside this review's scope (excluded/roadmap): "
                     + ", ".join(scope["excluded_or_roadmap"]))
    if scope.get("partial"):
        parts.append(f"{len(scope['partial'])} discipline(s) partially covered "
                     f"(see the Engineering Scope Matrix)")
    if not parts:
        return ""
    return ("Scope: a clean result covers only the included disciplines. "
            + ". ".join(parts) + ". ")


def lead_consolidate(panel: dict[str, Any]) -> dict[str, Any]:
    """Synthesise the specialist reports. Receives ONLY the panel — not the design and
    not the raw review — so a second independent review is impossible by construction.
    Deduplicates, ranks, pairs interactions, aggregates missing information, and
    produces the executive summary and risk register."""
    reports = panel["specialist_reports"]

    # 1) collect + dedupe (same rule on same element reported once, worst status kept)
    seen: dict[tuple, dict[str, Any]] = {}
    for key, rep in reports.items():
        for f in rep["findings"]:
            k = (str(f.get("rule_id")), str((f.get("element") or {}).get("id")))
            keep = seen.get(k)
            if keep is None or _SEVERITY_RANK.get(f.get("status"), 9) < \
                    _SEVERITY_RANK.get(keep["finding"].get("status"), 9):
                seen[k] = {"finding": f, "owner": rep["specialist"]}
    consolidated = [v["finding"] | {"owner": v["owner"]} for v in seen.values()]

    # 2) rank by severity then weight
    issues = [f for f in consolidated if f.get("status") in ("fail", "warning")]
    issues.sort(key=lambda f: (_SEVERITY_RANK.get(f.get("status"), 9),
                               -float(f.get("weight", 0) or 0)))

    # 3) risk register
    register = [{
        "rank": i + 1,
        "severity": _SEVERITY_LABEL.get(f.get("status"), "?"),
        "rule": f.get("rule_id"),
        "element": (f.get("element") or {}).get("id"),
        "owner": f.get("owner"),
        "measured": f.get("measured_value"),
        "required": f.get("required_value"),
        "code_reference": f.get("clause_reference"),
        "consequence": (f.get("explanation") or {}).get("answer", "")[:220],
        "recommended_action": ((f.get("remediation") or {}).get("summary")
                               or (f.get("remediation") or {}).get("action") or ""),
    } for i, f in enumerate(issues)]

    # 4) interactions
    interactions = [{"name": name, "narrative": text}
                    for name, cond, text in _INTERACTIONS if cond(consolidated)]

    # 5) cross-discipline missing information (same item flagged by >= 2 specialists,
    #    plus every High-severity absence)
    missing_all: list[dict[str, Any]] = []
    for key, rep in reports.items():
        for m in rep["information_missing"]:
            missing_all.append(m | {"raised_by": rep["specialist"]})
    by_item: dict[str, list[dict[str, Any]]] = {}
    for m in missing_all:
        by_item.setdefault(m["item"], []).append(m)
    shared_missing = [{"item": item, "raised_by": [x["raised_by"] for x in xs],
                       "severity": xs[0]["severity"]}
                      for item, xs in by_item.items()
                      if len(xs) >= 2 or xs[0]["severity"] == "High"]

    # 6) executive summary + revision priorities
    n_fail = sum(1 for f in consolidated if f.get("status") == "fail")
    n_warn = sum(1 for f in consolidated if f.get("status") == "warning")
    n_pass = sum(1 for f in consolidated if f.get("status") == "pass")
    top = register[:3]
    priorities = [f"{r['severity']}: {r['rule']} on {r['element']} "
                  f"(owner: {r['owner']})" for r in top]
    summary = (
        f"The panel of {len(reports)} specialist reviewers examined the design in "
        f"parallel and reported {len(consolidated)} deduplicated observations: "
        f"{n_fail} High, {n_warn} Medium, {n_pass} passing. "
        f"{len(interactions)} cross-disciplinary interaction(s) and "
        f"{len(shared_missing)} shared missing-information item(s) were identified. "
        + ("Priorities for revision: " + "; ".join(priorities) + ". "
           if priorities else "No revision priorities: no failing findings. ")
        + "".join(f"Declared gap: {rep['specialist']} scope not reviewable in this "
                   f"build. " for rep in reports.values()
                   if "DECLARED GAP" in rep.get("scope_reviewed", ""))
        + _scope_caveat(panel.get("scope") or {})
        + _extraction_caveat(panel.get("extraction") or {})
        + _workflow_caveat(panel.get("workflow") or {})
        + _revision_caveat(panel.get("revision") or {})
        + "This synthesis introduces no new engineering checks; every entry traces "
          "to a specialist finding.")

    return {
        "executive_summary": summary,
        "scope_limitations": panel.get("scope") or {},
        "risk_register": register,
        "interactions": interactions,
        "shared_missing_information": shared_missing,
        "revision_priorities": priorities,
        "counts": {"high": n_fail, "medium": n_warn, "passing": n_pass,
                   "specialists": len(reports)},
    }


def run_panel_review(review: dict[str, Any]) -> dict[str, Any]:
    """Convenience: specialists in parallel, then Lead synthesis."""
    panel = run_panel(review)
    return {"panel": panel, "lead": lead_consolidate(panel)}
