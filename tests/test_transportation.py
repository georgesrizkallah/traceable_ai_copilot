"""Transportation and Site Access Screening: the brief's eight scenarios plus
integration. No traffic engineering — declarations, completeness, and the one
geometric check (pedestrian/vehicle segment intersection) only."""
from __future__ import annotations

from pathlib import Path

from src.traceable_copilot.transportation_site_access import screen_transportation

ROOT = Path(__file__).resolve().parents[1]


def _complete_site():
    """Scenario 7 baseline: a simple, fully declared site access concept."""
    return {
        "site_access_points": [
            {"id": "A1", "type": "vehicular", "width_m": 6.0,
             "geometry": "bellmouth R=6m", "sight_distance_basis": "90m @ 50km/h",
             "distance_to_intersection_m": 40},
            {"id": "A2", "type": "pedestrian"}],
        "adjacent_roads": [{"classification": "local collector",
                            "direction": "two-way"}],
        "internal_roads": [{"id": "R1", "width_m": 6.0,
                            "serves": ["fire", "service", "waste", "dropoff"],
                            "polyline": [{"x": 0, "y": 0}, {"x": 50, "y": 0}]}],
        "parking": {"count_basis": "1/80 m2 demo rate",
                    "accessible_basis": "2 bays adjacent to entrance"},
        "loading": {"bays_basis": "1 bay, 10 m rigid"},
        "dropoff": {"capacity_basis": "3-car lay-by"},
        "pedestrian_routes": [
            {"id": "P1", "continuous_sidewalk": True, "controlled_crossing": True,
             "polyline": [{"x": 0, "y": 5}, {"x": 50, "y": 5}]}],
        "accessible_routes": [{"id": "AR1", "from": "parking", "to": "entrance"}],
        "fire_access": {"required": True, "route": "R1", "width_m": 4.5,
                        "turning_area": "hammerhead at east end",
                        "hydrant_interface": "hydrant H1 on R1",
                        "egress_discharge_reviewed": True},
        "service_access": {"route": "R1", "waste_route": "R1"},
        "traffic_study": {"required": True,
                          "trip_generation_basis": "demo rates, 120 pk-hr trips",
                          "public_transport_interface": "bus stop 150 m"},
        "design_basis": {"occupancy_classification": "office",
                         "parking_basis": "demo rate"},
    }


def test_scenario_1_no_access_points_is_high():
    findings, s = screen_transportation({"site": {"plot": True}})
    f = next(x for x in findings if x["rule_id"] == "TRA-SITE-ACCESS-MISSING")
    assert f["severity"] == "High"
    assert f["finding_type"] == "missing_information"
    assert f["human_reviewer_required"] is True
    assert s["site_access"] == "NOT DEFINED"
    assert "no traffic" in f["explanation"]["answer"].lower()


def test_scenario_2_fire_access_required_but_missing_is_high():
    d = _complete_site()
    d["fire_access"] = {"required": True}
    findings, s = screen_transportation(d)
    f = next(x for x in findings if x["rule_id"] == "TRA-FIRE-ACCESS-MISSING"
             and x["severity"] == "High")
    assert "access route" in " ".join(f["calculation"]["missing"])
    assert "INCOMPLETE" in s["fire_access"]


def test_scenario_3_parking_basis_missing_is_medium():
    d = _complete_site()
    d.pop("parking"); d["design_basis"].pop("parking_basis")
    findings, _ = screen_transportation(d, d["design_basis"])
    f = next(x for x in findings if x["rule_id"] == "TRA-PARKING-BASIS-MISSING")
    assert f["severity"] == "Medium"


def test_scenario_4_pedestrian_route_crossing_vehicle_route_is_high():
    """Geometric: P1 crosses R1 with no controlled crossing — the segment
    intersection finds it; a declared-only conflict reaches the same finding."""
    d = _complete_site()
    d["pedestrian_routes"] = [
        {"id": "P1", "continuous_sidewalk": True,
         "polyline": [{"x": 25, "y": -5}, {"x": 25, "y": 5}]}]  # crosses R1 y=0
    findings, s = screen_transportation(d)
    f = next(x for x in findings if x["rule_id"] == "TRA-PEDESTRIAN-CONFLICT-RISK"
             and x["severity"] == "High")
    assert f["calculation"]["vehicle_route"] == "R1"
    assert s["pedestrian_conflicts"] == 1
    # declared, no geometry
    d2 = _complete_site()
    d2["pedestrian_routes"] = [{"id": "P2", "crosses_vehicle_route": True,
                                "continuous_sidewalk": True}]
    f2 = next(x for x in screen_transportation(d2)[0]
              if x["rule_id"] == "TRA-PEDESTRIAN-CONFLICT-RISK"
              and x["severity"] == "High")
    assert f2["calculation"]["declared"] is True


def test_scenario_5_dropoff_missing_for_school_is_high():
    d = _complete_site()
    d.pop("dropoff")
    d["design_basis"]["occupancy_classification"] = "school"
    findings, _ = screen_transportation(d, d["design_basis"])
    f = next(x for x in findings if x["rule_id"] == "TRA-DROPOFF-BASIS-MISSING")
    assert f["severity"] == "High"
    # office tower (10+ storeys) is Medium
    d2 = _complete_site()
    d2.pop("dropoff")
    d2["storeys"] = [{"id": f"L{k}"} for k in range(12)]
    f2 = next(x for x in screen_transportation(d2, d2["design_basis"])[0]
              if x["rule_id"] == "TRA-DROPOFF-BASIS-MISSING")
    assert f2["severity"] == "Medium"


def test_scenario_6_tis_threshold_unavailable_is_requires_review():
    d = _complete_site()
    d.pop("traffic_study")
    findings, s = screen_transportation(d, d["design_basis"], profile={})
    f = next(x for x in findings if x["rule_id"] == "TRA-TIS-REQUIRES-REVIEW")
    assert f["finding_type"] == "requires_review"  # never fake compliance
    assert f["status"] == "warning"
    assert "cannot be determined" in f["explanation"]["answer"]
    assert s["tis"] == "requires review"


def test_scenario_7_complete_simple_site_has_no_high_findings():
    findings, s = screen_transportation(_complete_site())
    assert not [f for f in findings if f["severity"] == "High"], \
        [(f["rule_id"], f["element"]["id"]) for f in findings
         if f["severity"] == "High"]
    assert s["site_access"] == "defined"
    assert "complete" in s["fire_access"]
    assert all(f["status"] in ("info", "warning") for f in findings)  # no pass


def test_scenario_8_construction_access_missing_for_large_project():
    d = _complete_site()
    d["design_basis"]["gross_floor_area"] = 25000
    findings, _ = screen_transportation(d, d["design_basis"])
    f = next(x for x in findings
             if x["rule_id"] == "TRA-CONSTRUCTION-ACCESS-MISSING")
    assert f["finding_type"] == "advisory" and f["severity"] == "Medium"
    assert "staging" in " ".join(f["calculation"]["missing"])


def test_integration_service_routing_matrix_register_report():
    from src.traceable_copilot.engine_service import review_drawing
    from src.traceable_copilot.review_panel import owner_of, run_panel, lead_consolidate
    from src.traceable_copilot.finding_contract import validate_finding
    from src.traceable_copilot.report import build_markdown_report
    ga = str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf")
    # GA has no transport context: screening not applicable, no TRA noise
    r0 = review_drawing(ga, explainer_backend="deterministic")
    assert not any(f["rule_id"].startswith("TRA-") for f in r0["findings"])
    assert r0["summary"]["transport_screening"]["applicable"] is False
    # matrix: partial engine, not reviewable without inputs, named in the Lead
    row = next(x for x in r0["scope_matrix"]["rows"]
               if x["discipline"] == "Transportation / Site Access")
    assert row["review_status"] == "partially included"
    assert not row["reviewable_now"]
    lead = lead_consolidate(run_panel(r0))
    assert "Transportation / Site Access" in lead["executive_summary"]
    # with transport data: findings appear, owned, contract-valid, reported
    r = review_drawing(ga, explainer_backend="deterministic",
                       transport_data={"site_access_points": [
                           {"id": "A1", "type": "vehicular"}],
                           "fire_access": {"required": True}})
    ts = [f for f in r["findings"] if f["rule_id"].startswith("TRA-")]
    assert ts
    for f in ts:
        assert owner_of(f["rule_id"]) == "building_compliance"
        assert validate_finding(f) == [], validate_finding(f)
    rep = run_panel(r)["specialist_reports"]["building_compliance"]
    assert any(f["rule_id"].startswith("TRA-") for f in rep["findings"])
    assert any("no traffic engineering" in e["assumption_text"]
               for e in r["assumption_register"]["entries"])
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "## Transportation and Site Access Screening" in md
    assert "Required specialist follow-up" in md
