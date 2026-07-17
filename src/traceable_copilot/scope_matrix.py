"""Engineering Scope Matrix — the review's coverage declaration.

The Design Basis module declares what the review *assumes*; this module
declares what the review *covers*. A clean report over four disciplines is not
multidisciplinary approval, and the professional failure mode this artifact
prevents is exactly that misreading. The matrix is generated before the review
runs, from four real sources — the implemented rule packs (the ownership map's
rule families), the design's available entities, the declared design basis,
and the Known Gaps register — and it is rendered in the dashboard, exported in
the report, and referenced by the Lead Reviewer's executive summary.

Status vocabulary (per row):

* ``included`` — a deterministic engine exists and its required inputs are
  present in this design.
* ``partially included`` — an engine covers part of the discipline; the
  uncovered remainder is named in known_gaps and in the limitations section.
* ``excluded (deselected)`` — an engine exists but the user deselected the
  discipline for this review.
* ``roadmap`` — no deterministic engine exists; nothing is reviewed, and no
  advisory text pretends otherwise.
* ``requires uploaded code`` — reviewable mechanics exist but only against
  demonstration rules until a licensed code pack is provided.

Orthogonal to status, every selected row carries ``reviewable_now`` with a
reason: a discipline the user selected whose required inputs are absent is
marked **selected but not reviewable** rather than silently dropped — the
matrix never lets absence look like a pass.
"""
from __future__ import annotations

from typing import Any

# Each row: discipline, owner (panel key or None), rule packs, codes, required
# design inputs (design-model keys, any-of semantics noted), optional inputs,
# deterministic checks, AI advisory functions, known gaps (register-aligned),
# engine: True (full), "partial", or False (roadmap).
_ROWS: list[dict[str, Any]] = [
    dict(discipline="Architecture / Building Code", owner="building_compliance",
         engine=True, rule_packs=["EG-*", "DIM-*", "ZONE-*", "OCC-*"],
         codes=["IBC-style demonstration profile", "jurisdiction overlays"],
         required=["rooms", "doors"], optional=["site"],
         checks=["egress widths/counts/travel over the connectivity graph",
                 "room dimensions", "occupancy loads", "setbacks"],
         advisory=["finding prioritisation"],
         gaps=["demonstration clauses, not adopted editions (register #7)"]),
    dict(discipline="Interior Architecture / Space Planning", owner="building_compliance",
         engine="partial", rule_packs=["DIM-*", "LAY-*"],
         codes=["demonstration profile"], required=["rooms"], optional=["doors"],
         checks=["minimum room dimensions", "layout coherence"],
         advisory=[], gaps=["furniture-level planning and clearances not reviewed"]),
    dict(discipline="Fire / Life Safety", owner="building_compliance",
         engine="partial", rule_packs=["FIRE-*", "EG-*"],
         codes=["demonstration fire provisions"], required=["rooms", "doors"],
         optional=["site"], checks=["fire-provision presence", "egress package"],
         advisory=[], gaps=["no full fire-code analysis, smoke control, or "
                            "fire-resistance rating verification"]),
    dict(discipline="Accessibility", owner="building_compliance",
         engine="partial", rule_packs=["ACC-*"],
         codes=["demonstration accessibility provisions"],
         required=["rooms", "doors"], optional=[],
         checks=["accessible-route and clearance basics"],
         advisory=[], gaps=["full accessibility-standard coverage not implemented"]),
    dict(discipline="Structural Analysis", owner="structural_analysis",
         engine="partial", rule_packs=["STR-GLOBAL-*", "ST-COLUMN-SLENDER",
                                       "action-coherence probes"],
         codes=["EN 1990/1991 (demonstration)"], required=["members|steel_members"],
         optional=["storeys", "lateral_elements", "transfer_elements"],
         checks=["global system screening (definition, gravity path, lateral "
                 "concept, diaphragm, transfers, stability assumptions, "
                 "irregularity, robustness basis)", "actions stated per member",
                 "slenderness flags", "combination-statement probe"],
         advisory=[], gaps=["screening is conceptual only — no numerical global "
                            "analysis: combinations, stiffness, second-order "
                            "effects are declared or flagged, never computed "
                            "(register #3)"]),
    dict(discipline="Reinforced Concrete", owner="concrete",
         engine=True, rule_packs=["ST-FLEXURE/SHEAR/PUNCHING/RHO/SPACING/ANCHOR/LAP"],
         codes=["EN 1992 (demonstration)"], required=["members"],
         optional=["project.concrete"], checks=["flexure", "shear with links",
                 "compression", "punching", "reinforcement limits", "crack-control spacing"],
         advisory=[], gaps=["prestressing, strut-and-tie, detailed anchorage (register #4)"]),
    dict(discipline="Steel", owner="steel",
         engine=True, rule_packs=["STL-*"],
         codes=["EN 1993 (demonstration)"], required=["steel_members|connections"],
         optional=[], checks=["classification", "bending", "shear",
                 "flexural buckling", "lateral-torsional buckling (6.3.2.2)",
                 "N+M", "bolt shear", "fillet welds"],
         advisory=[], gaps=["moment-gradient C1, 6.3.2.3 rolled curves, base plates, "
                            "connections beyond bolt/weld shear (register #1)"]),
    dict(discipline="Foundations", owner="foundation",
         engine=True, rule_packs=["foundation completeness/geometry probes"],
         codes=["EN 1997 interface (demonstration)"], required=["foundations"],
         optional=["members"], checks=["footing presence for verticals",
                 "geometry completeness", "punching-check custody"],
         advisory=[], gaps=["rafts and pile caps beyond presence checks"]),
    dict(discipline="Geotechnical", owner="geotechnical",
         engine=True, rule_packs=["GEO-* (mechanics + completeness screening)"],
         codes=["EN 1997 (demonstration)"], required=["foundations"],
         optional=["boreholes", "groundwater", "recommended_foundations",
                   "geotechnical_hazards", "pile_requirements"],
         checks=["bearing capacity", "sliding", "settlement (shallow pads)",
                 "groundwater probe", "report/borehole/parameter completeness "
                 "screening", "hazard register screening", "retaining/"
                 "excavation/pile basis screening", "structural interface gaps"],
         advisory=[], gaps=["pile, retaining and excavation MECHANICS remain "
                            "absent — the screening flags missing basis, it "
                            "computes nothing (register #2)"]),
    dict(discipline="Transportation / Site Access", owner="building_compliance",
         engine="partial", rule_packs=["TRA-*"],
         codes=["governance screening (no code thresholds shipped)"],
         required=["site_access_points|adjacent_roads|site|parking|fire_access"],
         optional=["pedestrian_routes", "internal_roads", "traffic_study",
                   "construction_logistics"],
         checks=["site access definition", "driveway/junction declarations",
                 "internal circulation completeness", "parking/loading/"
                 "drop-off basis", "pedestrian-vehicle conflict (geometric "
                 "where polylines exist)", "fire/emergency access basis",
                 "TIS requirement screening", "construction logistics"],
         advisory=[], gaps=["no traffic engineering: trip generation, capacity "
                            "and simulation are out of scope; TIS thresholds "
                            "absent from profiles are requires-review, never "
                            "compliance"]),
    dict(discipline="Civil / Site Constraints", owner="building_compliance",
         engine="partial", rule_packs=["ZONE-*"],
         codes=["demonstration zoning provisions"], required=["site"],
         optional=[], checks=["setbacks against plot"],
         advisory=[], gaps=["grading, drainage, utilities not reviewed"]),
    dict(discipline="MEP Coordination", owner="coordination",
         engine="partial", rule_packs=["MEP-*", "COORD-*"],
         codes=["demonstration services thresholds"], required=["rooms"],
         optional=["members|steel_members"],
         checks=["duct/fire-damper coordination", "equipment loads on structure",
                 "sprinkler/water supply", "ventilation/electrical basics"],
         advisory=[], gaps=["MEP systems design and sizing are excluded — only "
                            "cross-discipline coordination geometry is reviewed"]),
    dict(discipline="Sustainability / Resilience", owner="building_compliance",
         engine="partial", rule_packs=["ENV-*"],
         codes=["demonstration environmental basics"], required=["rooms"],
         optional=[], checks=["daylight and ventilation basics"],
         advisory=[], gaps=["energy modelling, LCA, climate resilience not reviewed"]),
    dict(discipline="Drawing / BIM Extraction", owner="coordination",
         engine=True, rule_packs=["ingestion warnings promoted to findings", "LAY-*"],
         codes=["n/a — extraction quality"], required=["ingestion"],
         optional=[], checks=["DXF/IFC parsing with confidence grading",
                 "extraction-warning surfacing"],
         advisory=[], gaps=["raster symbol recognition and OCR minimal (register #6)"]),
    dict(discipline="QA/QC Documentation", owner="qa_qc",
         engine=True, rule_packs=["DATA-*", "DB-*"],
         codes=["n/a — documentation quality"], required=[],
         optional=[], checks=["missing fields", "unrecognised uses",
                 "unit statements", "design-basis declaration", "orphan custody"],
         advisory=[], gaps=[]),
    dict(discipline="Multidisciplinary Coordination", owner="coordination",
         engine=True, rule_packs=["COORD-*", "multi-discipline bank"],
         codes=["demonstration multi-discipline clauses"],
         required=["rooms|members|steel_members"], optional=[],
         checks=["door/egress", "duct/damper", "equipment-load",
                 "sprinkler/water-supply pairings"],
         advisory=[], gaps=[]),
]

_OWNER_LABEL = {"building_compliance": "Building Compliance & Services Reviewer",
                "structural_analysis": "Structural Analysis Reviewer",
                "concrete": "Concrete Reviewer", "steel": "Steel Reviewer",
                "foundation": "Foundation Reviewer", "geotechnical": "Geotechnical Reviewer",
                "coordination": "Drawing & Coordination Reviewer",
                "qa_qc": "QA/QC Reviewer", None: "— (no reviewer: roadmap)"}

ALL_DISCIPLINES = [r["discipline"] for r in _ROWS]


def _have(design: dict[str, Any], key: str) -> bool:
    """'a|b' means any-of; a bare key means that design collection is non-empty."""
    d = design or {}
    return any(bool(d.get(k)) for k in key.split("|"))


def build_scope_matrix(design: dict[str, Any] | None,
                       design_basis: dict[str, Any] | None = None,
                       selected_disciplines: list[str] | None = None,
                       uploaded_code_packs: list[str] | None = None
                       ) -> dict[str, Any]:
    """The governance artifact: one evaluated row per discipline, plus rollups.
    Generated before the review executes; deterministic in its inputs."""
    design = design or {}
    basis = design_basis if design_basis is not None else design.get("design_basis") or {}
    selected = selected_disciplines if selected_disciplines is not None else list(ALL_DISCIPLINES)
    acknowledged = basis.get("demo_rule_warning_acknowledged") is True
    rows = []
    for r in _ROWS:
        sel = r["discipline"] in selected
        missing = [k for k in r["required"] if not _have(design, k)]
        available = [k for k in r["required"] if _have(design, k)]
        if r["engine"] is False:
            status = "roadmap"
        elif not sel:
            status = "excluded (deselected)"
        elif r["engine"] == "partial":
            status = "partially included"
        else:
            status = "included"
        # Demonstration rules apply to every code-based row until licensed packs
        # are uploaded; that is a *labelling* fact (register #7) enforced through
        # the design basis (DB-MISSING-DEMO-RULE-WARNING-ACKNOWLEDGED), not a
        # coverage gate — the matrix must describe what actually runs.
        demo_rules = bool(r["codes"]) and not (uploaded_code_packs or [])
        reviewable = sel and r["engine"] is not False and not missing
        if sel and not reviewable:
            reason = ("no deterministic engine (roadmap)" if r["engine"] is False
                      else "required inputs missing: " + ", ".join(missing))
            reviewable_note = f"selected but not reviewable — {reason}"
        elif not sel:
            reviewable_note = "not selected for this review"
        else:
            reviewable_note = "reviewable now"
        conf = ("n/a" if not sel or r["engine"] is False else
                "specialist confidence dampened one grade when this discipline's "
                "design-basis items are undeclared" if r["owner"] in
                ("geotechnical", "steel", "concrete", "structural_analysis",
                 "building_compliance") else "inherits ingestion confidence")
        statement = (f"{r['discipline']}: {status}"
                     + (f"; {reviewable_note}" if "not reviewable" in reviewable_note else "")
                     + (f". Known gaps: {'; '.join(r['gaps'])}." if r["gaps"] else "."))
        rows.append({
            "discipline": r["discipline"], "review_status": status,
            "implemented_rule_packs": list(r["rule_packs"]),
            "applicable_codes_or_demo_rules": list(r["codes"]),
            "required_inputs": list(r["required"]),
            "optional_inputs": list(r["optional"]),
            "unavailable_inputs": missing, "available_inputs": available,
            "deterministic_checks_available": list(r["checks"]),
            "AI_advisory_functions_available": list(r["advisory"]),
            "known_gaps": list(r["gaps"]),
            "reviewer_owner": _OWNER_LABEL[r["owner"]],
            "confidence_impact": conf,
            "demo_rules_apply": demo_rules,
            "demo_acknowledged": acknowledged,
            "selected": sel, "reviewable_now": reviewable,
            "reviewable_note": reviewable_note,
            "report_statement": statement,
        })
    not_reviewable = [x["discipline"] for x in rows
                      if x["selected"] and not x["reviewable_now"]]
    limited = [x for x in rows if x["review_status"] in
               ("roadmap", "excluded (deselected)", "partially included",
                "requires uploaded code") or x["known_gaps"]]
    return {
        "rows": rows,
        "selected_disciplines": selected,
        "counts": {s: sum(1 for x in rows if x["review_status"] == s)
                   for s in ("included", "partially included",
                             "excluded (deselected)", "roadmap",
                             "requires uploaded code")},
        "selected_but_not_reviewable": not_reviewable,
        "limitations": [{"discipline": x["discipline"],
                         "review_status": x["review_status"],
                         "known_gaps": x["known_gaps"],
                         "unavailable_inputs": x["unavailable_inputs"]}
                        for x in limited],
        "warning_banner": (f"{len(not_reviewable)} selected discipline(s) are NOT "
                           f"reviewable in this run: {', '.join(not_reviewable)}. "
                           f"A clean report does not cover them."
                           if not_reviewable else None),
        "disclaimer": "This matrix is the review's coverage declaration. A clean "
                      "report certifies nothing outside the included rows, and "
                      "nothing at all in the legal sense: demonstration rules are "
                      "not adopted code.",
    }
