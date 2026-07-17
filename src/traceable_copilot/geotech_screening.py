"""Geotechnical Report Completeness and Risk Screening (GEO-* screening IDs).

The platform's geotechnical mechanics stop at shallow-pad bearing, sliding and
settlement. This module adds the layer a real geotechnical reviewer starts
with: **is the geotechnical basis complete enough to support the design
decisions being made on it?** It performs no geotechnical design — no bearing
theory, no pile capacity, no earth pressure computation happens here — and it
cannot substitute for a geotechnical engineer. What it does deterministically
is screen the declared basis for completeness and for hazard categories left
unaddressed, with every gap emitted as a finding that requires human review.

Relevance gating: every check fires only where the design makes it relevant —
groundwater severity escalates only when a basement or deep excavation exists,
liquefaction only where seismic design is declared or the basis flags it,
retaining parameters only where retaining works exist, pile basis only where
deep foundations are selected. Where no project-specific criterion exists (the
brief's borehole-count case), the finding is ``requires_review``, never a
non-compliance claim: adequacy of investigation scope is a professional
judgment this module refuses to fake.

Status reconciliation follows the structural-screening precedent: the
screening vocabulary (missing_information / requires_review / conceptual_risk
/ advisory) lives in ``finding_type``; canonical statuses stay info/warning;
``fail`` and ``pass`` are structurally unreachable; every finding carries
``human_reviewer_required``.

Extended schema (all optional): ``geotechnical_report_summary``,
``boreholes[]`` (id, location, depth_m), ``soil_layers[]``, ``groundwater``
{level_m, seasonal_variation}, ``lab_tests[]``, ``field_tests[]``,
``recommended_foundations`` {type, founding_depth_m, bearing_kpa,
settlement_mm, differential_settlement, ground_improvement,
excavation_support, dewatering, construction_constraints},
``geotechnical_hazards`` {liquefaction, slope_stability, expansive_soils,
soft_clay, karst, made_ground, contamination, aggressivity, seismic_site_class,
flood_groundwater — each screened/addressed or absent}, ``basement``,
``excavation_requirements``, ``retaining_requirements``, ``adjacent_structures``,
``pile_requirements``, ``design_parameters``, ``geotechnical_assumptions``.
The legacy schedule (foundations[] with soil objects) remains the fallback.
"""
from __future__ import annotations

from typing import Any

_CL = None  # screening findings claim no clause: they cite the review's governance scope, not code content — clause_reference None keeps the citation gate's population honest

_TYPE_STATUS = {"missing_information": "info", "requires_review": "warning",
                "conceptual_risk": "warning", "advisory": "info"}

_HAZARDS = ("liquefaction", "slope_stability", "expansive_soils", "soft_clay",
            "karst", "made_ground", "contamination", "aggressivity",
            "seismic_site_class", "flood_groundwater")


def _f(idx: int, rule: str, element: str, ftype: str, severity: str,
       explanation: str, action: str, calc: dict[str, Any] | None = None
       ) -> dict[str, Any]:
    return {"finding_id": f"GS-{idx:03d}", "rule_id": rule,
            "discipline": "geotechnical",
            "element": {"id": element, "type": "geotechnical_basis"},
            "status": _TYPE_STATUS[ftype], "finding_type": ftype,
            "severity": severity, "human_reviewer_required": True,
            "clause_reference": _CL,
            "calculation": calc or {},
            "explanation": {"answer": explanation
                            + " [Early-stage completeness screening only: no "
                              "geotechnical design was performed and this "
                              "module does not replace a geotechnical "
                              "engineer.]"},
            "recommended_action": action}


def _relevant(d: dict[str, Any], basis: dict[str, Any]) -> bool:
    return any(d.get(k) for k in ("foundations", "boreholes", "soil_layers",
                                  "geotechnical_report_summary", "basement",
                                  "retaining_requirements", "pile_requirements",
                                  "excavation_requirements")) \
        or any(basis.get(k) not in (None, "", False)
               for k in ("geotechnical_report_available",
                         "geotechnical_design_approach",
                         "foundation_type_assumed"))


def screen_geotech_basis(design: dict[str, Any],
                         basis: dict[str, Any] | None = None
                         ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    d = design or {}
    basis = basis or d.get("design_basis") or {}
    if not _relevant(d, basis):
        return [], {"applicable": False,
                    "note": "no geotechnical context in the design model or "
                            "basis — screening not applicable"}
    out: list[dict[str, Any]] = []
    i = 0
    checklist_total, checklist_have = 0, 0

    def add(*args: Any, **kw: Any) -> None:
        nonlocal i
        i += 1
        out.append(_f(i, *args, **kw))

    def item(present: Any) -> bool:
        nonlocal checklist_total, checklist_have
        checklist_total += 1
        ok = present not in (None, "", [], {})
        checklist_have += 1 if ok else 0
        return ok

    founds = d.get("foundations") or []
    report = basis.get("geotechnical_report_available") is True \
        or bool(d.get("geotechnical_report_summary"))
    basement = bool(d.get("basement")) or bool(d.get("excavation_requirements"))
    retaining = bool(d.get("retaining_requirements")) \
        or any(str(m.get("type", "")) == "retaining_wall"
               for m in d.get("members", []) or [])
    piles = bool(d.get("pile_requirements")) or "pile" in str(
        (d.get("recommended_foundations") or {}).get("type", "")).lower() \
        or "pile" in str(basis.get("foundation_type_assumed", "")).lower()
    seismic = bool(basis.get("seismic_design_basis")) \
        or basis.get("liquefaction_screening_required") is True
    hazards = d.get("geotechnical_hazards") or {}
    gw = d.get("groundwater") or {}
    gw_known = item(gw.get("level_m") if gw else
                    next((f.get("soil", {}).get("groundwater_depth_m")
                          for f in founds
                          if (f.get("soil") or {}).get("groundwater_depth_m")
                          is not None), None))

    # ---------------- A. investigation availability ----------------
    # `report` is a computed boolean (not a declared field), so False means
    # ABSENT here — unlike declared recommendation fields where False is an
    # answer. Passing `report or None` keeps item()'s declared-value semantics.
    if not item(report or None):
        add("GEO-REPORT-MISSING", "geotechnical_report",
            "missing_information", "Critical" if founds else "High",
            "No geotechnical report is available"
            + (" while foundation design is proceeding — every bearing, "
               "settlement and durability conclusion rests on undocumented "
               "ground." if founds else "."),
            "Commission or attach the geotechnical investigation report before "
            "relying on any foundation conclusion.", {})
    bh = d.get("boreholes") or []
    if report and not item(bh):
        add("GEO-BOREHOLE-DATA-MISSING", "boreholes", "missing_information",
            "Medium", "A geotechnical report is declared but no borehole logs, "
            "locations or depths are recorded in the model.",
            "Attach borehole logs with locations and termination depths.", {})
    elif bh:
        incomplete = [str(b.get("id", "?")) for b in bh
                      if not (b.get("location") and b.get("depth_m"))]
        if incomplete:
            add("GEO-BOREHOLE-DATA-MISSING", "boreholes", "missing_information",
                "Medium", f"Borehole records incomplete (location/depth): "
                f"{', '.join(incomplete)}.",
                "Complete the borehole location and depth records.", {})
        # adequacy of count: professional judgment — requires_review, never a claim
        add("GEO-BOREHOLE-DATA-MISSING", "borehole_count", "requires_review",
            "Low", f"{len(bh)} borehole(s) recorded. No project-specific "
            f"adequacy criterion exists in this profile; investigation scope "
            f"adequacy is a professional judgment.",
            "Confirm investigation scope against project scale and the "
            "applicable investigation standard.", {"boreholes": len(bh)})
    item(d.get("lab_tests") or d.get("field_tests"))
    if not gw_known:
        add("GEO-GROUNDWATER-MISSING", "groundwater",
            "missing_information", "High" if (basement or founds) else "Medium",
            "Groundwater level is not reported"
            + (" for a project with a basement/deep excavation — water governs "
               "excavation support, uplift, dewatering and durability."
               if basement else "."),
            "Report groundwater level (and monitoring basis).", {})
    elif not item(gw.get("seasonal_variation")):
        add("GEO-GROUNDWATER-MISSING", "groundwater_seasonal", "advisory",
            "Low", "Seasonal groundwater variation is not addressed.",
            "Address seasonal/long-term groundwater variation at the next "
            "stage.", {})

    # ---------------- B. soil parameter completeness ----------------
    params = d.get("design_parameters") or {}
    soils = [f.get("soil") or {} for f in founds]
    def any_soil(key: str) -> bool:
        return bool(params.get(key)) or any(s.get(key) is not None for s in soils)
    missing_params = [label for key, label, relevant in [
        ("gamma_kN_m3", "unit weight", bool(founds)),
        ("phi_deg", "friction angle", bool(founds)),
        ("c_kpa", "cohesion", bool(founds)),
        ("cu_kpa", "undrained shear strength", bool(founds)),
        ("spt_cpt", "SPT/CPT data", report),
        ("E_mpa", "modulus/compressibility", bool(founds)),
        ("bearing_kpa", "allowable bearing pressure / design resistance",
         bool(founds)),
        ("aggressivity", "aggressivity / chemical exposure", bool(founds)),
        ("permeability", "permeability", basement),
    ] if relevant and not item(any_soil(key))]
    if seismic and not item(hazards.get("liquefaction") or params.get("liquefaction")):
        missing_params.append("liquefaction parameters")
    if missing_params:
        add("GEO-SOIL-PARAMETERS-INCOMPLETE", "design_parameters",
            "missing_information", "Medium",
            "Soil parameter set is incomplete for the relevant checks: "
            + ", ".join(missing_params) + ".",
            "Complete the parameter set from the investigation report.",
            {"missing": missing_params})

    # ---------------- C. foundation recommendation completeness ----------------
    rec = d.get("recommended_foundations") or {}
    if founds or rec:
        rec_missing = [label for key, label in [
            ("type", "recommended foundation type"),
            ("founding_depth_m", "founding depth"),
            ("bearing_kpa", "bearing capacity / design resistance"),
            ("ground_improvement", "ground improvement statement"),
            ("excavation_support", "excavation support requirements"),
            ("dewatering", "dewatering requirements"),
            ("construction_constraints", "construction constraints"),
        ] if not item(rec.get(key))]
        if rec_missing:
            add("GEO-FOUNDATION-RECOMMENDATION-MISSING", "recommendations",
                "missing_information",
                "High" if len(rec_missing) >= 5 else "Medium",
                "Foundation recommendations are incomplete: "
                + ", ".join(rec_missing) + ".",
                "Complete the recommendations from the geotechnical report.",
                {"missing": rec_missing})
        if not item(rec.get("settlement_mm") or basis.get("settlement_criteria")):
            add("GEO-SETTLEMENT-BASIS-MISSING", "settlement",
                "missing_information", "Medium",
                "No settlement estimate or criteria are stated.",
                "State the settlement estimate and acceptance criteria.", {})
        if not item(rec.get("differential_settlement")):
            add("GEO-DIFFERENTIAL-SETTLEMENT-MISSING", "differential_settlement",
                "missing_information", "Medium",
                "Differential settlement is not considered in the "
                "recommendations; uniform-settlement numbers alone hide the "
                "damaging component.",
                "Address differential settlement between adjacent supports.", {})

    # ---------------- D. hazard screening ----------------
    if seismic and hazards.get("liquefaction") in (None, ""):
        add("GEO-LIQUEFACTION-SCREENING-MISSING", "liquefaction",
            "missing_information", "High",
            "Seismic design is declared but liquefaction screening is not "
            "recorded.",
            "Screen liquefaction susceptibility (site class, fines, N/qc "
            "profile) per the seismic basis.", {})
    if (basis.get("slope_stability_relevant") is True
            and hazards.get("slope_stability") in (None, "")):
        add("GEO-SLOPE-STABILITY-SCREENING-MISSING", "slope_stability",
            "missing_information", "High",
            "Slope stability is declared relevant but no screening is recorded.",
            "Record the slope stability assessment basis.", {})
    unaddressed = [h for h in _HAZARDS
                   if h not in ("liquefaction", "slope_stability", "aggressivity")
                   and hazards.get(h) in (None, "")]
    if founds and unaddressed:
        add("GEO-SOIL-PARAMETERS-INCOMPLETE", "hazard_register",
            "requires_review", "Medium",
            "Hazard categories with no screened/addressed statement: "
            + ", ".join(x.replace("_", " ") for x in unaddressed)
            + ". Absence of a statement is not absence of the hazard.",
            "Record a screened/addressed statement per hazard category.",
            {"unaddressed": unaddressed})
    if founds and hazards.get("aggressivity") in (None, "") \
            and not any_soil("aggressivity"):
        add("GEO-AGGRESSIVE-GROUNDWATER-MISSING", "aggressivity",
            "missing_information", "High",
            "Buried concrete is being designed with no ground/groundwater "
            "aggressivity data: exposure class and cover for the foundations "
            "cannot be confirmed. This is a durability interface gap.",
            "Obtain chemical aggressivity data (sulfates, chlorides, pH) and "
            "communicate the exposure class to the durability review.", {})

    # ---------------- E. retaining / excavation ----------------
    if basement and not (params.get("earth_pressure") or params.get("phi_deg")
                         or any_soil("phi_deg")):
        add("GEO-RETAINING-PARAMETERS-MISSING", "basement",
            "missing_information", "High",
            "A basement exists but earth pressure parameters (or the strength "
            "parameters to derive them) are missing.",
            "Provide earth pressure / strength parameters for the basement "
            "walls.", {})
    if retaining and not (params.get("earth_pressure")
                          or (d.get("retaining_requirements") or {}).get(
                              "pressure_basis")):
        add("GEO-RETAINING-PARAMETERS-MISSING", "retaining_walls",
            "missing_information", "High",
            "Retaining works exist but no active/passive pressure basis is "
            "stated.",
            "State the earth pressure basis (at-rest/active/passive, surcharge, "
            "water).", {})
    exc = d.get("excavation_requirements") or {}
    deep = float(exc.get("depth_m") or 0) >= 3.0
    if deep and not (exc.get("support") and (exc.get("dewatering") or not gw_known)):
        add("GEO-DEEP-EXCAVATION-BASIS-MISSING", "excavation",
            "missing_information", "High",
            f"Deep excavation ({exc.get('depth_m')} m) without a stated "
            f"support{'' if exc.get('support') else ''} and dewatering basis.",
            "State the excavation support system and dewatering approach.",
            {"depth_m": exc.get("depth_m")})
    if (d.get("adjacent_structures") and (basement or deep)
            and not exc.get("movement_criteria")):
        add("GEO-DEEP-EXCAVATION-BASIS-MISSING", "adjacent_structures",
            "requires_review", "High",
            "Adjacent structures exist next to the excavation but no ground "
            "movement control criteria are stated.",
            "State movement limits and monitoring for adjacent structures.", {})

    # ---------------- F. pile / deep foundations ----------------
    if piles:
        pr = d.get("pile_requirements") or {}
        gaps = [label for key, label in [
            ("capacity_basis", "pile capacity basis"),
            ("load_test", "pile load test requirement"),
            ("group_effects", "group effects")] if not pr.get(key)]
        soft = hazards.get("soft_clay") or any(
            "soft" in str(l.get("description", "")).lower()
            for l in d.get("soil_layers") or [])
        if soft and not pr.get("negative_skin_friction"):
            gaps.append("negative skin friction (soft/compressible soils flagged)")
        if gaps:
            add("GEO-PILE-BASIS-MISSING", "piles", "missing_information", "High",
                "Deep foundations are selected but the pile design basis is "
                "incomplete: " + ", ".join(gaps) + ". Note the platform has no "
                "pile mechanics — nothing downstream verifies these.",
                "Provide the pile design basis items above from the "
                "geotechnical report.", {"missing": gaps})

    # ---------------- G. geotechnical-to-structural interface ----------------
    if founds and not d.get("reactions") \
            and not all((f.get("loads") or f.get("load_kN")) for f in founds):
        add("GEO-STRUCTURAL-INTERFACE-GAP", "reactions", "missing_information",
            "Medium", "Foundation reactions are not available from the "
            "structural model and not all footings carry scheduled loads.",
            "Provide support reactions per combination to the foundation "
            "review.", {})
    no_soil = [str(f.get("id", "?")) for f in founds if not f.get("soil")]
    if no_soil:
        add("GEO-STRUCTURAL-INTERFACE-GAP", "bearing_values",
            "missing_information", "High",
            f"Foundation bearing parameters are missing for footing(s) "
            f"{', '.join(no_soil)}: the foundation check has no geotechnical "
            f"values to check against.",
            "Attach soil parameters (or the report's design resistance) to "
            "each footing.", {"footings": no_soil})
    if founds and not basis.get("settlement_criteria"):
        add("GEO-STRUCTURAL-INTERFACE-GAP", "settlement_criteria",
            "advisory", "Medium",
            "Settlement criteria are not communicated to the structural/"
            "serviceability review.",
            "State settlement acceptance criteria in the design basis.", {})

    score = round(checklist_have / checklist_total, 3) if checklist_total else 0.0
    summary = {
        "applicable": True,
        "completeness_score": score,
        "report_available": bool(report),
        "groundwater_known": bool(gw_known),
        "context": {"foundations": len(founds), "basement": basement,
                    "retaining": retaining, "piles": piles, "seismic": seismic},
        "missing_critical": [f["rule_id"] for f in out
                             if f["severity"] in ("Critical", "High")],
        "hazards_requiring_review": [h for h in _HAZARDS
                                     if hazards.get(h) in (None, "")],
        "interface_gaps": [f["element"]["id"] for f in out
                           if f["rule_id"] == "GEO-STRUCTURAL-INTERFACE-GAP"],
        "counts": {"critical": sum(1 for f in out if f["severity"] == "Critical"),
                   "high": sum(1 for f in out if f["severity"] == "High"),
                   "medium": sum(1 for f in out if f["severity"] == "Medium"),
                   "low": sum(1 for f in out if f["severity"] == "Low")},
        "limitation": "completeness screening only — no geotechnical design "
                      "performed; adequacy judgments remain with a "
                      "geotechnical engineer",
    }
    return out, summary
