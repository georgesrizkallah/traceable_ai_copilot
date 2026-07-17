"""Tests for the engineering (structural + water-retaining) detailing checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.traceable_copilot.engineering_checks import run_engineering_checks

ROOT = Path(__file__).resolve().parents[1]
STRUCT_RULES = json.loads((ROOT / "data" / "struct_rules.json").read_text())
STRUCT_CLAUSES = json.loads((ROOT / "data" / "struct_clause_bank.json").read_text())


def _design(members, **proj):
    base = {"structure_type": "water_tank", "exposure_class": "XC4",
            "aggregate_max_mm": 20, "concrete": {"fck_mpa": 35}, "steel": {"fyk_mpa": 500}}
    base.update(proj)
    return {"project": base, "members": members}


def _run(members, **proj):
    return run_engineering_checks(_design(members, **proj), STRUCT_RULES, STRUCT_CLAUSES)


def _by_rule(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def test_layers_fit_flags_too_many_layers():
    # 200 mm wall, 30 cover, 10 link, 20 mm bars -> avail 120, pitch 45 -> max 3 layers.
    m = [{"id": "W", "type": "wall", "thickness_mm": 200, "width_mm": 1000, "cover_mm": 30,
          "link_dia_mm": 10, "reinforcement": {"main_bar_dia_mm": 20, "layers": 4, "bars_per_layer": 4}}]
    f = _by_rule(_run(m), "ST-LAYERS-FIT")[0]
    assert f["status"] == "fail"
    assert f["measured_value"] == 4
    assert f["required_value"] == "<= 3"
    assert "fits at most 3" in f["message"]


def test_layers_fit_passes_when_layers_fit():
    m = [{"id": "W", "type": "wall", "thickness_mm": 300, "width_mm": 1000, "cover_mm": 40,
          "link_dia_mm": 10, "reinforcement": {"main_bar_dia_mm": 16, "layers": 2, "bars_per_layer": 7}}]
    f = _by_rule(_run(m), "ST-LAYERS-FIT")[0]
    assert f["status"] == "pass"


def test_cover_fails_for_aggressive_exposure():
    m = [{"id": "W", "type": "wall", "thickness_mm": 300, "width_mm": 1000, "cover_mm": 25,
          "reinforcement": {"main_bar_dia_mm": 16, "layers": 2, "bars_per_layer": 6}}]
    f = _by_rule(_run(m, exposure_class="XC4"), "ST-COVER-EXPOSURE")[0]
    assert f["status"] == "fail"          # XC4 needs 30 + 10 = 40 mm
    assert f["required_value"] == 40


def test_waterstop_present_in_band_passes():
    m = [{"id": "W", "type": "wall", "thickness_mm": 300, "width_mm": 1000, "cover_mm": 40,
          "reinforcement": {"main_bar_dia_mm": 16, "layers": 2, "bars_per_layer": 7},
          "joints": [{"type": "construction", "location": "wall_base", "waterstop": True,
                      "waterstop_height_above_base_mm": 100}]}]
    f = _by_rule(_run(m), "WR-WATERSTOP-BASE-JOINT")[0]
    assert f["status"] == "pass"
    assert f["basis"] == "good_practice"


def test_waterstop_missing_fails():
    m = [{"id": "W", "type": "wall", "thickness_mm": 300, "width_mm": 1000, "cover_mm": 40,
          "reinforcement": {"main_bar_dia_mm": 16, "layers": 2, "bars_per_layer": 7},
          "joints": [{"type": "construction", "location": "wall_base", "waterstop": False}]}]
    f = _by_rule(_run(m), "WR-WATERSTOP-BASE-JOINT")[0]
    assert f["status"] == "fail"
    assert "no waterstop" in f["message"].lower()


def test_waterstop_out_of_band_warns():
    m = [{"id": "W", "type": "wall", "thickness_mm": 300, "width_mm": 1000, "cover_mm": 40,
          "reinforcement": {"main_bar_dia_mm": 16, "layers": 2, "bars_per_layer": 7},
          "joints": [{"type": "construction", "location": "wall_base", "waterstop": True,
                      "waterstop_height_above_base_mm": 300}]}]
    f = _by_rule(_run(m), "WR-WATERSTOP-BASE-JOINT")[0]
    assert f["status"] == "warning"


def test_water_retaining_only_for_wr_structures():
    # An ordinary building wall should not get water-retaining checks.
    m = [{"id": "W", "type": "wall", "thickness_mm": 200, "width_mm": 1000, "cover_mm": 30,
          "reinforcement": {"main_bar_dia_mm": 12, "layers": 2, "bars_per_layer": 6}}]
    findings = run_engineering_checks(
        {"project": {"structure_type": "building", "exposure_class": "XC1"}, "members": m},
        STRUCT_RULES, STRUCT_CLAUSES)
    assert _by_rule(findings, "WR-WATERSTOP-BASE-JOINT") == []
    assert _by_rule(findings, "WR-WALL-MIN-THK") == []


def test_span_depth_warns_for_thin_slab():
    m = [{"id": "S", "type": "slab", "thickness_mm": 200, "width_mm": 1000, "span_mm": 5000,
          "support_condition": "simply_supported", "cover_mm": 30,
          "reinforcement": {"main_bar_dia_mm": 12, "layers": 1, "bars_per_layer": 7}}]
    f = _by_rule(_run(m, structure_type="building"), "ST-SPAN-DEPTH")[0]
    assert f["status"] == "warning"       # 5000 / ~164 = 30.5 > 20


def test_min_reinforcement_flagged_when_too_little_steel():
    m = [{"id": "W", "type": "wall", "thickness_mm": 300, "width_mm": 1000, "cover_mm": 40,
          "reinforcement": {"as_provided_mm2": 100}}]   # far below 0.002*1000*300 = 600
    f = _by_rule(_run(m), "ST-RHO-MIN")[0]
    assert f["status"] == "fail"


def test_applicability_gating_skips_incomplete_members():
    # No reinforcement / cover -> cover and layer checks should not fire.
    m = [{"id": "W", "type": "wall", "thickness_mm": 300}]
    findings = _run(m)
    assert _by_rule(findings, "ST-COVER-EXPOSURE") == []
    assert _by_rule(findings, "ST-LAYERS-FIT") == []


def test_service_integration_structural_grounded():
    from src.traceable_copilot.engine_service import review_drawing

    path = ROOT / "data" / "structural" / "water_tank_demo.json"
    if not path.exists():
        pytest.skip("structural demo missing")
    r = review_drawing(str(path))
    # Structural + water-retaining findings present and grounded.
    disc = {f.get("discipline") for f in r["findings"]}
    assert "structural" in disc and "water_retaining" in disc
    layers = next(f for f in r["findings"]
                  if f["rule_id"] == "ST-LAYERS-FIT" and f["status"] == "fail")
    assert layers["explanation"]["groundedness_score"] >= 0.5
    assert layers.get("clause", {}).get("reference") == "EC2 8.2 / detailing"
    # Discipline rollup separates code from good practice.
    assert r["summary"]["disciplines"]["water_retaining"]["good_practice"] >= 1
