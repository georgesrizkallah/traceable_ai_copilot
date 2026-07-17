"""Geotechnical checks (EC7 bearing/sliding/settlement) and structural annotation
parsing from drawing text — verified against hand calculations."""
from __future__ import annotations

import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- geotech math
def test_bearing_factors_match_tabulated_values():
    """EC7 Annex D factors must reproduce the standard tabulated values."""
    from src.traceable_copilot.geotech_analysis import bearing_factors
    cases = {0: (1.00, 5.14, 0.00), 20: (6.40, 14.83, 3.93),
             30: (18.40, 30.14, 20.09), 35: (33.30, 46.12, 45.23)}
    for phi, (nq, nc, ng) in cases.items():
        f = bearing_factors(phi)
        assert abs(f["Nq"] - nq) < 0.01, f"Nq at phi={phi}"
        assert abs(f["Nc"] - nc) < 0.01, f"Nc at phi={phi}"
        assert abs(f["Ngamma"] - ng) < 0.01, f"Ngamma at phi={phi}"


def test_bearing_check_hand_calculation():
    """Full bearing check reproduced by hand for a 2.2x2.2 pad."""
    from src.traceable_copilot.geotech_analysis import check_bearing, GAMMA_RV
    f = {"id": "F1", "B_m": 2.2, "L_m": 2.2, "depth_m": 1.2, "V_kN": 850,
         "soil": {"phi_deg": 32, "c_kPa": 4, "gamma_kN_m3": 18.5}}
    r = check_bearing(f)
    # hand: q_ed = 850 / 4.84 = 175.6 kPa
    assert abs(r["q_ed_kpa"] - 175.6) < 0.1
    # q_rd = q_ult / gamma_Rv, and utilisation consistent
    assert abs(r["q_rd_kpa"] - r["q_ult_kpa"] / GAMMA_RV) < 0.2
    assert abs(r["utilisation"] - r["q_ed_kpa"] / r["q_rd_kpa"]) < 0.01
    assert r["ok"] is True


def test_settlement_and_sliding_checks():
    from src.traceable_copilot.geotech_analysis import check_settlement, check_sliding
    f = {"id": "F2", "B_m": 1.5, "L_m": 1.5, "depth_m": 1.0, "V_kN": 1450, "H_kN": 30,
         "soil": {"phi_deg": 28, "c_kPa": 2, "gamma_kN_m3": 18, "E_mpa": 20}}
    st = check_settlement(f)
    # q_net = 1450/2.25 - 18 = 626.4 kPa; s = 626.4*1.5*(1-0.09)*1.12/20000 m = 47.9 mm
    assert abs(st["settlement_mm"] - 47.9) < 0.2
    assert st["ok"] is False                      # exceeds the 25 mm limit
    sl = check_sliding(f)
    # h_rd = 1450*tan28/1.1 = 701 kN
    assert abs(sl["h_rd_kn"] - 1450 * math.tan(math.radians(28)) / 1.1) < 0.5
    assert sl["ok"] is True


def test_geotech_findings_have_citations_and_statuses():
    from src.traceable_copilot.geotech_analysis import run_geotech_checks
    design = {"foundations": [
        {"id": "F1", "B_m": 2.2, "L_m": 2.2, "depth_m": 1.2, "V_kN": 850, "H_kN": 45,
         "soil": {"phi_deg": 32, "c_kPa": 4, "gamma_kN_m3": 18.5, "E_mpa": 28}},
        {"id": "F2", "B_m": 1.5, "L_m": 1.5, "depth_m": 1.0, "V_kN": 1450,
         "soil": {"phi_deg": 28, "c_kPa": 2, "gamma_kN_m3": 18, "E_mpa": 20}},
    ]}
    out = run_geotech_checks(design)
    assert len(out) == 5                          # F1: 3 checks, F2: bearing+settlement
    assert all(x["clause_reference"].startswith("EN 1997-1") for x in out)
    statuses = {x["status"] for x in out}
    assert "pass" in statuses and "fail" in statuses
    assert all(x["discipline"] == "geotechnical" for x in out)


# ---------------------------------------------------------------- annotations
def test_annotation_parser_reads_reinforcement_cover_and_strength():
    """The core requirement: reinforcement layers, cover and compressive strength
    are read from plain drawing text."""
    from src.traceable_copilot.struct_annotations import parse_structural_annotations
    r = parse_structural_annotations([
        "CONCRETE C30/37   STEEL B500B",
        "BEAM B1 300x500 span=7500 2x3T25 T10@200 cover=35 Med=280 Ved=210",
        "SLAB S1 h=200 span=6000 T12@150 cover=25 Med=48",
        "FOOTING F1 2.2x2.2 d=1.2 V=850 H=45 phi=32 c=4 gamma=18.5 E=28",
    ])
    assert r["materials"]["concrete"]["fck_mpa"] == 30.0       # compressive strength
    assert r["materials"]["steel"]["fyk_mpa"] == 500.0
    b1 = next(m for m in r["members"] if m["id"] == "B1")
    assert b1["cover_mm"] == 35.0                              # concrete cover
    assert b1["reinforcement"]["layers"] == 2                  # reinforcement layers
    assert b1["reinforcement"]["bars_per_layer"] == 3
    assert b1["reinforcement"]["main_bar_dia_mm"] == 25
    assert b1["link_dia_mm"] == 10 and b1["reinforcement"]["link_spacing_mm"] == 200
    s1 = next(m for m in r["members"] if m["id"] == "S1")
    assert s1["reinforcement"]["bar_spacing_mm"] == 150        # mesh spacing on slab
    f1 = r["foundations"][0]
    assert f1["B_m"] == 2.2 and f1["soil"]["phi_deg"] == 32.0


def test_structural_ga_dxf_drives_ec2_and_geotech_end_to_end():
    """A DXF whose schedule text carries members and footings must produce EC2
    capacity findings and geotechnical findings through the full pipeline."""
    from src.traceable_copilot.engine_service import review_drawing
    dxf = ROOT / "data" / "drawings" / "structural_ga_demo.dxf"
    if not dxf.exists():
        pytest.skip("structural GA demo not present")
    r = review_drawing(str(dxf), explainer_backend="deterministic")
    ing = r["design"].get("ingestion", {})
    assert ing.get("structural_members_parsed", 0) >= 5
    assert ing.get("foundations_parsed", 0) >= 2
    assert r["design"].get("project", {}).get("concrete", {}).get("fck_mpa") == 30.0
    rules = {x.get("rule_id", "") for x in r["findings"]}
    assert "ST-FLEXURE-ULS" in rules                # EC2 capacity ran
    assert "GEO-BEARING" in rules                   # geotech ran
    geo = [x for x in r["findings"] if x.get("discipline") == "geotechnical"]
    assert {"pass", "fail"} <= {x["status"] for x in geo}
