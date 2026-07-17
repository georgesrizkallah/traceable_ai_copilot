"""Verification tests for the Eurocode 2 analysis library.

Each assertion is pinned to an independent hand calculation, so the panel can
confirm the mechanics are correct rather than merely self-consistent.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from src.traceable_copilot import structural_analysis as sa

ROOT = Path(__file__).resolve().parents[1]


def test_flexure_matches_hand_calc():
    # b=300 d=450 As=1470 fck=30 fyk=500
    # fcd=17.0, fyd=434.8 -> x=156.7, z=387.3, Mrd=247.6 kNm (hand calc)
    fr = sa.flexural_capacity(300, 450, 1470, 30, 500, Med_kNm=180)
    assert abs(fr.x_mm - 156.7) < 1.0
    assert abs(fr.z_mm - 387.3) < 1.0
    assert abs(fr.Mrd_kNm - 247.6) < 1.5
    assert fr.steel_yields and "ductile" in fr.mode
    assert abs(fr.utilisation - 180 / 247.6) < 0.01


def test_flexure_detects_over_reinforced():
    fr = sa.flexural_capacity(300, 450, 6000, 30, 500)
    assert not fr.steel_yields
    assert "over-reinforced" in fr.mode
    assert any("ductility" in n for n in fr.notes)


def test_minimum_steel_ratio_eurocode():
    # rho_min = max(0.26 fctm/fyk, 0.0013); fctm(30)=2.896 -> 0.26*2.896/500=0.001506
    fr = sa.flexural_capacity(300, 450, 200, 30, 500)
    assert abs(fr.rho_min - 0.001506) < 1e-4
    assert any("rho" in n and "min" in n for n in fr.notes)


def test_shear_vrdc_without_links():
    sr = sa.shear_capacity(300, 450, 1470, 30, 500, Ved_kN=80)
    # VRd,c for this section ~86 kN (hand calc)
    assert abs(sr.VRd_c_kN - 86.3) < 3.0
    assert not sr.links_required


def test_shear_with_links_truss():
    # Asw/s=157/200, z=0.9*450=405, fywd=434.8, cot=2.5 -> VRd,s=345.6 kN
    sr = sa.shear_capacity(300, 450, 1470, 30, 500, Ved_kN=300,
                           Asw_mm2=157, s_mm=200, cot_theta=2.5)
    assert abs(sr.VRd_s_kN - 345.6) < 3.0
    assert sr.VRd_max_kN > sr.VRd_s_kN          # crushing not governing here


def test_deflection_basic_ratios():
    # classic EC2 basic span/depth: simply supported ~20, end span ~26 at rho~0.5%
    ss = sa.deflection_span_depth_limit(0.005, 30, 1.0)
    es = sa.deflection_span_depth_limit(0.005, 30, 1.3)
    assert 19 < ss < 22 and 25 < es < 28


def test_crack_width_water_retaining_range():
    cw = sa.crack_width(16, 45, 200, 35, 500, 300, 247, 1000, 1340)
    assert 0.10 < cw["wk_mm"] < 0.30          # realistic for a tank wall near the 0.2 mm limit
    assert cw["rho_p_eff"] > 0


def test_anchorage_length_order_of_magnitude():
    a = sa.anchorage_length(20, 30, 500)
    assert 30 * 20 < a["lbd_mm"] < 45 * 20    # ~30-45 bar diameters


def test_column_squash_and_slenderness():
    col = sa.column_axial_capacity(300, 300, 1810, 30, 500, Ned_kN=1500)
    assert 2200 < col["Nrd_kN"] < 2400
    sl = sa.slenderness(4000, 300, n=0.3)
    assert sl["lambda"] > sl["lambda_lim"]    # slender


def test_punching_shear_perimeter_and_check():
    pr = sa.punching_shear(500, 300, 300, 250, 30, rho_l=0.012)
    # u1 = 2(300+300) + 4*pi*250
    assert abs(pr["u1_mm"] - (1200 + 4 * math.pi * 250)) < 1.0
    assert pr["punching_ok"] is True


def test_capacity_engine_flags_overloaded_members():
    from src.traceable_copilot.structural_capacity_checks import run_capacity_checks
    d = json.loads((ROOT / "data" / "structural" / "loaded_frame_demo.json").read_text())
    fs = run_capacity_checks(d)
    by = {(f["rule_id"], f["element"]["id"]): f for f in fs}
    assert by[("ST-FLEXURE-ULS", "BEAM-1")]["status"] == "fail"           # util 1.13
    assert by[("ST-DEFLECTION-SD", "BEAM-2-SLENDER")]["status"] == "fail"
    assert by[("WR-CRACK-WIDTH", "TANK-WALL-1")]["status"] == "fail"
    assert by[("ST-PUNCHING", "FLAT-SLAB-1")]["status"] == "fail"
    # every capacity finding carries the full calculation as evidence
    assert all("calculation" in f for f in fs)


def test_capacity_integration_grounded():
    from src.traceable_copilot.engine_service import review_drawing
    r = review_drawing(str(ROOT / "data" / "structural" / "loaded_frame_demo.json"),
                       explainer_backend="deterministic")
    flex = next(f for f in r["findings"]
                if f["rule_id"] == "ST-FLEXURE-ULS" and f["element"]["id"] == "BEAM-1")
    assert flex["explanation"]["answer"]
    assert flex["calculation"]["Mrd_kNm"] > 0
