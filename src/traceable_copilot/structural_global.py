"""Global Structural System Screening (STR-GLOBAL-*).

The platform's structural checks are member- and schedule-level; this module
adds the layer above them: **does the overall structural system cohere at
early design stage?** It is screening, not analysis — no stiffness matrix, no
modal properties, no member forces are computed, and nothing here can pass a
building as structurally safe. What it can do deterministically is verify that
a coherent system has been *declared*, that the declared system has no visible
conceptual holes (gravity path, lateral directions, diaphragm, transfers), and
that the information a real global analysis would need actually exists —
emitting missing-information and conceptual-risk findings where it does not.

Status reconciliation with the commissioning brief: the platform's canonical
status vocabulary ({pass, warning, fail, info}) is contract-enforced across
the benchmark, panel ranking and dashboard; the brief's screening vocabulary
(missing_information / requires_review / conceptual_risk / advisory) is
carried in ``finding_type`` — the contract's taxonomy field — with statuses
mapped conservatively: missing_information and advisory render as ``info``,
requires_review and conceptual_risk as ``warning``, and **never** ``fail``
(constraint 1–2: screening cannot fail a building it did not analyse) and
never ``pass`` (a screening that finds nothing emits nothing rather than
certifying). Every finding sets ``human_reviewer_required`` explicitly.

Scope gate: a design with no structural content at all (no members, steel,
foundations, or extended-schema entities) is not screened — an architectural
fit-out does not need a lateral system, and emitting STR-GLOBAL noise on every
floor plan would train users to ignore the module.

Extended schema (all optional, canonical model keys): ``storeys[]``,
``grids[]``, ``vertical_elements[]`` (id, type, storey, supported_by,
position {x,y}), ``horizontal_elements[]`` (id, type, storey, cantilever_m),
``lateral_elements[]`` (id, type, direction X/Y, storey, position, length_m),
``transfer_elements[]`` (id, type, storey, reactions_available),
``diaphragms[]``, ``structural_system`` {gravity, lateral, materials,
diaphragm, foundation_strategy}, ``load_cases``, ``load_combinations``,
``reactions``, ``stability_assumptions`` {effective_lengths, bracing},
``robustness_basis``. Where the extended schema is absent the module falls
back to the legacy schedule (members/steel_members/foundations) for what it
can see, and reports the rest as missing — never inferred.

Overlap rule (panel): element *presence* on the legacy schedule (a column
without a footing) is Foundation-Reviewer scope; **storey continuity** on the
extended schema (a vertical element whose support chain does not reach a
foundation) is owned here. The two never double-report the same element.
"""
from __future__ import annotations

from typing import Any

_CL = None  # screening findings claim no clause: they cite the review's governance scope, not code content — clause_reference None keeps the citation gate's population honest

_TYPE_STATUS = {"missing_information": "info", "requires_review": "warning",
                "conceptual_risk": "warning", "advisory": "info"}


def _f(idx: int, rule: str, element: str, ftype: str, severity: str,
       explanation: str, action: str, calc: dict[str, Any] | None = None
       ) -> dict[str, Any]:
    return {"finding_id": f"SG-{idx:03d}", "rule_id": rule,
            "discipline": "structural_analysis",
            "element": {"id": element, "type": "structural_system"},
            "status": _TYPE_STATUS[ftype], "finding_type": ftype,
            "severity": severity, "human_reviewer_required": True,
            "clause_reference": _CL,
            "calculation": calc or {},
            "explanation": {"answer": explanation
                            + " [Early-stage screening only: no global analysis "
                              "was performed and this module cannot pass a "
                              "building as structurally safe.]"},
            "recommended_action": action}


def _has_structural_content(d: dict[str, Any]) -> bool:
    return any(d.get(k) for k in ("members", "steel_members", "foundations",
                                  "vertical_elements", "horizontal_elements",
                                  "lateral_elements", "transfer_elements",
                                  "storeys", "structural_system"))


def screen_global_structure(design: dict[str, Any],
                            basis: dict[str, Any] | None = None
                            ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run sections A–G; return (findings, screening summary for UI/report)."""
    d = design or {}
    basis = basis or d.get("design_basis") or {}
    if not _has_structural_content(d):
        return [], {"applicable": False,
                    "note": "no structural content in the design model — "
                            "global screening not applicable"}
    out: list[dict[str, Any]] = []
    i = 0

    def add(*args: Any, **kw: Any) -> None:
        nonlocal i
        i += 1
        out.append(_f(i, *args, **kw))

    sys_ = d.get("structural_system") or {}
    gravity = sys_.get("gravity") or basis.get("gravity_system") \
        or basis.get("structural_system")
    lateral = sys_.get("lateral") or basis.get("lateral_system")
    materials = sys_.get("materials") or basis.get("material_systems")
    verts = d.get("vertical_elements") or []
    horiz = d.get("horizontal_elements") or []
    lats = d.get("lateral_elements") or []
    transfers = d.get("transfer_elements") or []
    storeys = d.get("storeys") or []
    legacy_verts = [m for m in d.get("members", []) or []
                    if m.get("type") in ("column", "wall")] \
        + [m for m in d.get("steel_members", []) or []
           if m.get("type") == "steel_column"]

    # ---------------- A. system definition ----------------
    missing_def = [name for name, val in
                   [("gravity system", gravity), ("material systems", materials),
                    ("foundation support strategy",
                     sys_.get("foundation_strategy")
                     or basis.get("foundation_type_assumed")),
                    ("primary vertical elements", verts or legacy_verts),
                    ("primary horizontal elements",
                     horiz or [m for m in d.get("members", []) or []
                               if m.get("type") in ("beam", "slab")])]
                   if not val]
    if missing_def:
        add("STR-GLOBAL-SYSTEM-MISSING", "structural_system",
            "missing_information", "High" if "gravity system" in missing_def
            else "Medium",
            "The structural system definition is incomplete; undeclared: "
            + ", ".join(missing_def) + ". A review cannot judge coherence of a "
            "system that has not been stated.",
            "Declare the items above (design basis or structural_system object) "
            "and identify primary elements on the schedule.",
            {"undeclared": missing_def})

    # ---------------- B. gravity load path ----------------
    founded = {str(v.get("id")) for v in verts if v.get("supported_by") == "foundation"}
    by_id = {str(v.get("id")): v for v in verts}
    for v in verts:
        vid = str(v.get("id"))
        chain, cur, seen = [vid], v, {vid}
        while True:
            sup = cur.get("supported_by")
            if sup == "foundation":
                break
            if sup in (None, "") or str(sup) not in by_id or str(sup) in seen:
                sev = "High"
                ftype = "requires_review" if sup in (None, "") else "conceptual_risk"
                add("STR-GLOBAL-GRAVITY-PATH-GAP", vid, ftype, sev,
                    f"Vertical element {vid} (storey {v.get('storey', '?')}) has "
                    f"no continuous support chain to a foundation"
                    + (f": support '{sup}' is not identifiable." if sup else
                       ": no support stated — a floating vertical element."),
                    "Identify the supporting element or transfer structure for "
                    "this vertical, or correct the model.",
                    {"support_chain": chain, "declared_support": sup})
                break
            seen.add(str(sup)); chain.append(str(sup)); cur = by_id[str(sup)]
        if v.get("on_transfer") and vid not in founded:
            add("STR-GLOBAL-TRANSFER-RISK", vid, "requires_review", "High",
                f"Vertical element {vid} is carried on a transfer element: the "
                f"gravity path depends entirely on that transfer's adequacy, "
                f"which this screening does not verify.",
                "Provide transfer element design actions and reactions for "
                "member-level verification.", {})

    # ---------------- C. lateral stability concept ----------------
    if not lateral and not lats:
        add("STR-GLOBAL-LATERAL-SYSTEM-MISSING", "structural_system",
            "missing_information", "High",
            "No lateral-force-resisting system is declared and no lateral "
            "elements (shear walls, braced frames, moment frames, cores) are "
            "identified. Gravity design alone does not make a building stand.",
            "Declare the lateral system in each principal direction and "
            "identify its elements.", {})
    elif lats:
        dirs = {str(e.get("direction", "")).upper() for e in lats}
        for axis in ("X", "Y"):
            if axis not in dirs:
                add("STR-GLOBAL-LATERAL-DIRECTION-MISSING", f"direction_{axis}",
                    "missing_information", "High",
                    f"No lateral elements are identified in the {axis} "
                    f"principal direction; stability must exist in both.",
                    f"Identify the lateral system acting in {axis}.",
                    {"directions_present": sorted(dirs)})
        # torsion: stiffness-centroid eccentricity proxy (length-weighted)
        pos = [e for e in lats if isinstance(e.get("position"), dict)]
        plan = d.get("plan_extent") or {}
        if pos and plan.get("x_m") and plan.get("y_m"):
            for axis, span in (("x", float(plan["x_m"])), ("y", float(plan["y_m"]))):
                w = [(float(e["position"].get(axis, 0)),
                      float(e.get("length_m", 1.0))) for e in pos]
                cw = sum(p * l for p, l in w) / max(sum(l for _, l in w), 1e-9)
                ecc = abs(cw - span / 2.0) / span
                if ecc > 0.15:
                    add("STR-GLOBAL-TORSION-RISK", f"eccentricity_{axis}",
                        "conceptual_risk", "High" if ecc > 0.30 else "Medium",
                        f"Lateral elements are eccentric in plan ({axis}: "
                        f"stiffness centroid at {ecc:.0%} of the plan dimension "
                        f"from centre, length-weighted proxy). Torsional "
                        f"response is a conceptual risk.",
                        "Rebalance lateral elements or verify torsional "
                        "behaviour in the global analysis.",
                        {"axis": axis, "eccentricity_ratio": round(ecc, 3)})
        # soft/weak storey: per-storey lateral-length proxy
        if storeys and any(e.get("storey") is not None for e in lats):
            per = {s.get("id"): 0.0 for s in storeys}
            for e in lats:
                if e.get("storey") in per:
                    per[e["storey"]] += float(e.get("length_m", 1.0))
            ordered = [per[s.get("id")] for s in storeys]
            for k in range(len(ordered) - 1):
                above = ordered[k + 1]
                if above > 0 and ordered[k] < 0.7 * above:
                    add("STR-GLOBAL-SOFT-STORY-RISK",
                        str(storeys[k].get("id")), "requires_review", "High",
                        f"Storey {storeys[k].get('id')} has "
                        f"{ordered[k]:.1f} m of lateral-element length against "
                        f"{above:.1f} m on the storey above (< 70%): a "
                        f"conceptual soft/weak-storey indicator on a crude "
                        f"length proxy, not a stiffness calculation.",
                        "Verify storey stiffness and strength distribution in "
                        "the global analysis.",
                        {"storey_length_m": round(ordered[k], 2),
                         "above_length_m": round(above, 2)})
        elif not storeys and lats:
            add("STR-GLOBAL-SOFT-STORY-RISK", "storeys", "missing_information",
                "Medium", "Storey definitions are absent, so vertical "
                "regularity of the lateral system cannot even be screened.",
                "Provide storeys[] with lateral elements assigned per storey.", {})
    if not (d.get("diaphragms") or sys_.get("diaphragm")):
        add("STR-GLOBAL-DIAPHRAGM-MISSING", "diaphragm", "missing_information",
            "Medium", "Diaphragm action is not stated: how lateral forces reach "
            "the lateral system (rigid/flexible diaphragm, collectors, chords) "
            "is undeclared.",
            "State the diaphragm assumption and collector/chord strategy.", {})

    # ---------------- D. design action completeness ----------------
    cases = {str(c).lower() for c in (d.get("load_cases") or [])}
    absent = [c for c in ("dead", "live", "wind", "seismic")
              if not any(c in x for x in cases)]
    combos = d.get("load_combinations") or basis.get("load_combinations_defined")
    if not combos:
        add("STR-GLOBAL-COMBINATION-MISSING", "load_combinations",
            "missing_information", "Medium",
            "Load combinations are not stated"
            + (f"; load cases undeclared: {', '.join(absent)}" if absent else "")
            + ". Member actions cannot be judged as governing without them.",
            "State the combination set (e.g. EN 1990 6.10) and the lateral "
            "load basis for the project location.",
            {"cases_missing": absent})
    if transfers or verts:
        if not d.get("reactions"):
            add("STR-GLOBAL-FOUNDATION-REACTION-MISSING", "reactions",
                "missing_information", "High" if transfers else "Medium",
                "No support reactions are available"
                + (" and transfer elements exist — foundation and transfer "
                   "verification both depend on them." if transfers else
                   " for foundation review."),
                "Provide support reactions per combination for foundation "
                "(and transfer) verification.", {})

    # ---------------- E. stability / second-order ----------------
    stab = d.get("stability_assumptions") or {}
    if (verts or legacy_verts) and not stab.get("effective_lengths"):
        add("STR-GLOBAL-SECOND-ORDER-REVIEW", "stability_assumptions",
            "requires_review", "Medium",
            "Effective-length / bracing assumptions are not stated for the "
            "vertical elements; member buckling checks elsewhere in this review "
            "rely on assumed values, and global second-order sensitivity is "
            "unassessed.",
            "State effective lengths and bracing assumptions; assess global "
            "second-order sensitivity (e.g. alpha_cr) in analysis.",
            {"verticals": len(verts) + len(legacy_verts)})
    if len(storeys) >= 4 and not stab.get("second_order_considered"):
        add("STR-GLOBAL-SECOND-ORDER-REVIEW", "global_sway",
            "conceptual_risk", "Medium",
            f"{len(storeys)} storeys with no statement on second-order "
            f"treatment: sway sensitivity must be assessed in the global "
            f"analysis.",
            "State whether second-order effects are considered and on what "
            "basis.", {"storeys": len(storeys)})

    # ---------------- F. irregularity / robustness ----------------
    for t in transfers:
        if not t.get("reactions_available"):
            add("STR-GLOBAL-TRANSFER-RISK", str(t.get("id")), "requires_review",
                "High",
                f"Transfer element {t.get('id')} has no reaction/action basis: "
                f"everything above it is conceptually unverified.",
                "Provide the transfer element's design actions and supporting "
                "reactions.", {})
    for h in horiz:
        c = float(h.get("cantilever_m") or 0)
        if c >= 3.0:
            add("STR-GLOBAL-TRANSFER-RISK", str(h.get("id")), "conceptual_risk",
                "Medium",
                f"Long cantilever ({c:.1f} m) on {h.get('id')}: deflection, "
                f"vibration and robustness sensitivity warrant early attention.",
                "Confirm the cantilever's serviceability and robustness basis.",
                {"cantilever_m": c})
    multi = len(storeys) >= 2 or transfers
    if multi and not (d.get("robustness_basis") or basis.get("robustness_basis")):
        add("STR-GLOBAL-ROBUSTNESS-BASIS-MISSING", "robustness",
            "missing_information", "Medium",
            "No robustness / progressive-collapse design basis is stated for a "
            "multi-storey or transfer-bearing structure.",
            "State the robustness strategy (ties, key elements, alternative "
            "load paths) per the applicable code.", {})

    # ---------------- G. serviceability concept ----------------
    if lats and not (basis.get("settlement_criteria") or d.get("drift_criteria")):
        add("STR-GLOBAL-SERVICEABILITY-CRITERIA-MISSING", "drift",
            "advisory", "Medium",
            "Drift criteria are not stated for a laterally loaded structure.",
            "State inter-storey and total drift limits.", {})
    if (horiz or d.get("members")) and not d.get("deflection_criteria") \
            and not basis.get("settlement_criteria"):
        add("STR-GLOBAL-SERVICEABILITY-CRITERIA-MISSING", "deflection",
            "advisory", "Low",
            "Project-level deflection criteria are not stated; member checks "
            "use demonstration span/depth indicators only.",
            "State deflection limits per element class.", {})
    occ = str(basis.get("occupancy_classification") or "")
    if not occ:
        add("STR-GLOBAL-SERVICEABILITY-CRITERIA-MISSING", "vibration",
            "advisory", "Low",
            "Vibration-sensitive occupancy cannot be screened: occupancy "
            "classification is undeclared.",
            "Declare occupancy; identify vibration-sensitive uses.", {})

    summary = {
        "applicable": True,
        "system": {"gravity": gravity or "NOT DECLARED",
                   "lateral": lateral or (f"{len(lats)} lateral element(s) "
                                          f"identified" if lats else "NOT DECLARED"),
                   "materials": materials or "NOT DECLARED",
                   "diaphragm": (d.get("diaphragms") or sys_.get("diaphragm"))
                   and "stated" or "NOT STATED"},
        "gravity_path": ("no extended vertical-element data (legacy schedule "
                         "only)" if not verts else
                         f"{sum(1 for f in out if f['rule_id'] == 'STR-GLOBAL-GRAVITY-PATH-GAP')} "
                         f"gap(s) in {len(verts)} vertical element(s)"),
        "transfer_risk": f"{sum(1 for f in out if f['rule_id'] == 'STR-GLOBAL-TRANSFER-RISK')} flag(s)",
        "stability_assumptions": "stated" if stab else "NOT STATED",
        "counts": {"high": sum(1 for f in out if f["severity"] == "High"),
                   "medium": sum(1 for f in out if f["severity"] == "Medium"),
                   "low": sum(1 for f in out if f["severity"] == "Low")},
        "limitation": "conceptual screening only — no global analysis performed; "
                      "nothing here passes the structure as safe",
    }
    return out, summary
