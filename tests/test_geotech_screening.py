"""Geotechnical Report Completeness and Risk Screening: the brief's eight
scenarios plus integration. Screening never designs, never passes, treats
absence of a statement as a gap, and defers adequacy judgments to humans."""
from __future__ import annotations

from pathlib import Path

from src.traceable_copilot.geotech_screening import screen_geotech_basis

ROOT = Path(__file__).resolve().parents[1]


def _full_shallow():
    """Scenario 2 baseline: shallow foundations with a complete basic basis."""
    return {
        "foundations": [{"id": "F1", "load_kN": 400,
                         "soil": {"phi_deg": 32, "c_kpa": 0, "gamma_kN_m3": 19,
                                  "E_mpa": 30, "cu_kpa": 80,
                                  "groundwater_depth_m": 6.0,
                                  "aggressivity": "XA1 confirmed",
                                  "bearing_kpa": 250, "spt_cpt": "SPT N=25"}}],
        "geotechnical_report_summary": "GI report ref GI-001",
        "boreholes": [{"id": "BH1", "location": "grid A1", "depth_m": 15},
                      {"id": "BH2", "location": "grid C3", "depth_m": 15}],
        "groundwater": {"level_m": 6.0, "seasonal_variation": "monitored, ±0.5 m"},
        "lab_tests": ["triaxial", "oedometer"],
        "recommended_foundations": {
            "type": "pad footings", "founding_depth_m": 1.5, "bearing_kpa": 250,
            "settlement_mm": 20, "differential_settlement": "1/500 checked",
            "ground_improvement": False, "excavation_support": "open cut, batter",
            "dewatering": False, "construction_constraints": "none identified"},
        "geotechnical_hazards": {h: "screened — not present" for h in
                                 ("liquefaction", "slope_stability",
                                  "expansive_soils", "soft_clay", "karst",
                                  "made_ground", "contamination", "aggressivity",
                                  "seismic_site_class", "flood_groundwater")},
        "design_parameters": {"permeability": "1e-6 m/s"},
        "design_basis": {"geotechnical_report_available": True,
                         "settlement_criteria": "25 mm total, 1/500 differential"},
    }


def test_scenario_1_no_geotech_report_is_critical():
    findings, s = screen_geotech_basis(
        {"foundations": [{"id": "F1", "soil": {"phi_deg": 30}}]})
    f = next(x for x in findings if x["rule_id"] == "GEO-REPORT-MISSING")
    assert f["severity"] == "Critical"          # foundation design proceeding
    assert f["finding_type"] == "missing_information"
    assert f["human_reviewer_required"] is True
    assert "does not replace a geotechnical engineer" in f["explanation"]["answer"]


def test_scenario_2_full_shallow_basis_has_no_critical_or_high_gaps():
    findings, s = screen_geotech_basis(_full_shallow())
    bad = [f for f in findings if f["severity"] in ("Critical", "High")]
    assert not bad, [(f["rule_id"], f["element"]["id"]) for f in bad]
    assert s["completeness_score"] > 0.9
    # borehole-count adequacy stays a requires_review judgment, never a claim
    count = next(x for x in findings
                 if x["element"]["id"] == "borehole_count")
    assert count["finding_type"] == "requires_review"
    assert "professional judgment" in count["explanation"]["answer"]
    # and nothing passes: statuses are info/warning only
    assert all(f["status"] in ("info", "warning") for f in findings)


def test_scenario_3_basement_without_groundwater_is_high():
    d = _full_shallow()
    d["basement"] = True
    d["groundwater"] = {}
    for f in d["foundations"]:
        f["soil"].pop("groundwater_depth_m")
    findings, _ = screen_geotech_basis(d)
    f = next(x for x in findings if x["rule_id"] == "GEO-GROUNDWATER-MISSING")
    assert f["severity"] == "High"
    assert "basement" in f["explanation"]["answer"]


def test_scenario_4_retaining_wall_without_pressure_basis_is_high():
    d = {"retaining_requirements": {"height_m": 4},
         "geotechnical_report_summary": "ref"}
    findings, _ = screen_geotech_basis(d)
    f = next(x for x in findings
             if x["rule_id"] == "GEO-RETAINING-PARAMETERS-MISSING")
    assert f["severity"] == "High" and f["element"]["id"] == "retaining_walls"


def test_scenario_5_seismic_without_liquefaction_screening_is_high():
    d = _full_shallow()
    d["design_basis"]["seismic_design_basis"] = "demonstration seismic zone"
    d["geotechnical_hazards"]["liquefaction"] = None
    findings, _ = screen_geotech_basis(d, d["design_basis"])
    f = next(x for x in findings
             if x["rule_id"] == "GEO-LIQUEFACTION-SCREENING-MISSING")
    assert f["severity"] == "High"


def test_scenario_6_pile_foundation_without_capacity_basis_is_high():
    d = _full_shallow()
    d["recommended_foundations"]["type"] = "bored piles"
    d["soil_layers"] = [{"description": "soft clay to 8 m"}]
    findings, _ = screen_geotech_basis(d)
    f = next(x for x in findings if x["rule_id"] == "GEO-PILE-BASIS-MISSING")
    assert f["severity"] == "High"
    missing = f["calculation"]["missing"]
    assert "pile capacity basis" in missing
    assert any("negative skin friction" in m for m in missing)  # soft clay flagged
    assert "no pile mechanics" in f["explanation"]["answer"]    # honesty statement


def test_scenario_7_missing_settlement_criteria():
    d = _full_shallow()
    d["recommended_foundations"].pop("settlement_mm")
    d["design_basis"].pop("settlement_criteria")
    findings, _ = screen_geotech_basis(d, d["design_basis"])
    f = next(x for x in findings if x["rule_id"] == "GEO-SETTLEMENT-BASIS-MISSING")
    assert f["severity"] == "Medium"
    # and the interface gap to structural/serviceability also fires
    assert any(x["rule_id"] == "GEO-STRUCTURAL-INTERFACE-GAP"
               and x["element"]["id"] == "settlement_criteria" for x in findings)


def test_scenario_8_aggressive_groundwater_missing_flags_durability_interface():
    d = _full_shallow()
    d["geotechnical_hazards"]["aggressivity"] = None
    for f in d["foundations"]:
        f["soil"].pop("aggressivity")
    findings, _ = screen_geotech_basis(d)
    f = next(x for x in findings
             if x["rule_id"] == "GEO-AGGRESSIVE-GROUNDWATER-MISSING")
    assert f["severity"] == "High"
    assert "durability interface" in f["explanation"]["answer"]
    assert "exposure class" in f["recommended_action"]


def test_integration_service_panel_register_report_dashboard():
    from src.traceable_copilot.engine_service import review_drawing
    from src.traceable_copilot.review_panel import owner_of, run_panel
    from src.traceable_copilot.finding_contract import validate_finding
    from src.traceable_copilot.report import build_markdown_report
    from src.traceable_copilot.dashboard_html import _geotech_screening_panel
    r = review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                       explainer_backend="deterministic")
    gs = [f for f in r["findings"] if str(f["finding_id"]).startswith("GS-")]
    assert gs and gs[0]["rule_id"] == "GEO-REPORT-MISSING"
    assert gs[0]["severity"] == "Critical"
    for f in gs:
        assert owner_of(f["rule_id"]) == "geotechnical"
        assert validate_finding(f) == [], validate_finding(f)
    rep = run_panel(r)["specialist_reports"]["geotechnical"]
    assert any(str(x["finding_id"]).startswith("GS-") for x in rep["findings"])
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "## Geotechnical Report Completeness and Risk Screening" in md
    assert "Completeness score" in md and "Limitations" in md
    html = _geotech_screening_panel(r["design"]["_geotech_screening"])
    assert "Geotechnical basis screening" in html and "NOT AVAILABLE" in html
    # geotech_data merge path: supplying the basis removes the Critical
    r2 = review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                        explainer_backend="deterministic",
                        geotech_data={"geotechnical_report_summary": "GI-001"})
    assert not any(f["rule_id"] == "GEO-REPORT-MISSING" for f in r2["findings"])
    # scope matrix row reflects the screening pack
    row = next(x for x in r["scope_matrix"]["rows"]
               if x["discipline"] == "Geotechnical")
    assert "screening" in " ".join(row["implemented_rule_packs"])
