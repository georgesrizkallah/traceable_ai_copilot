"""Tests for the multi-discipline checks engine and its service integration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.traceable_copilot.multidiscipline_checks import run_multidiscipline_checks

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def packs():
    rules = json.loads((ROOT / "data" / "discipline_rules.json").read_text())
    clauses = json.loads((ROOT / "data" / "discipline_clause_bank.json").read_text())
    return rules, clauses


def _byrule(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def test_empty_model_yields_nothing(packs):
    rules, clauses = packs
    assert run_multidiscipline_checks({}, rules, clauses) == []


def test_fire_sprinkler_required_but_absent(packs):
    rules, clauses = packs
    design = {"project": {"num_storeys": 6, "systems": {"sprinklered": False}},
              "rooms": [{"id": "R", "use": "office", "area_m2": 3000, "width_m": 20}]}
    f = _byrule(run_multidiscipline_checks(design, rules, clauses), "FIRE-SPRINKLER-REQ")[0]
    assert f["status"] == "fail" and f["discipline"] == "fire"
    assert f["clause"]["reference"] == "FIRE-SPR-1"


def test_fire_sprinkler_not_triggered_passes(packs):
    rules, clauses = packs
    design = {"project": {"num_storeys": 1, "systems": {"sprinklered": False}},
              "rooms": [{"id": "R", "use": "office", "area_m2": 200, "width_m": 10}]}
    f = _byrule(run_multidiscipline_checks(design, rules, clauses), "FIRE-SPRINKLER-REQ")[0]
    assert f["status"] == "pass"


def test_mep_clearance_fail_and_ventilation(packs):
    rules, clauses = packs
    design = {"rooms": [
        {"id": "E", "use": "electrical", "area_m2": 10, "width_m": 0.7, "equipment_clearance_m": 0.7},
        {"id": "O", "use": "office", "area_m2": 100, "ventilation_provided_l_s": 50}]}
    out = run_multidiscipline_checks(design, rules, clauses)
    assert _byrule(out, "MEP-ELEC-CLEARANCE")[0]["status"] == "fail"
    vent = _byrule(out, "MEP-VENTILATION-RATE")[0]
    assert vent["status"] == "warning" and vent["measured_value"] == 50


def test_plumbing_fixture_shortfall(packs):
    rules, clauses = packs
    design = {"project": {"systems": {"wc_count": 1}},
              "rooms": [{"id": "H", "use": "assembly", "area_m2": 500, "occupants": 300}]}
    f = _byrule(run_multidiscipline_checks(design, rules, clauses), "PLUMB-FIXTURE-COUNT")[0]
    assert f["status"] == "warning" and f["required_value"] >= 12


def test_accessibility_route_ramp_wc(packs):
    rules, clauses = packs
    design = {"project": {"public": True, "systems": {"accessible_wc_count": 0,
                          "ramps": [{"id": "R1", "rise_m": 1.0, "run_m": 6.0}]}},
              "rooms": [{"id": "C", "use": "corridor", "width_m": 0.9, "area_m2": 30}]}
    out = run_multidiscipline_checks(design, rules, clauses)
    assert _byrule(out, "ACC-ROUTE-WIDTH")[0]["status"] == "fail"
    assert _byrule(out, "ACC-RAMP-SLOPE")[0]["status"] == "fail"
    assert _byrule(out, "ACC-WC-PROVISION")[0]["status"] == "fail"


def test_environmental_daylight_and_lpd(packs):
    rules, clauses = packs
    design = {"rooms": [{"id": "O", "use": "office", "area_m2": 100,
                         "glazing_area_m2": 5, "lighting_power_w": 1500}]}
    out = run_multidiscipline_checks(design, rules, clauses)
    assert _byrule(out, "ENV-DAYLIGHT")[0]["status"] == "warning"      # 5% < 10%
    assert _byrule(out, "ENV-LPD")[0]["status"] == "warning"            # 15 W/m2 > 10


def test_all_five_disciplines_present_in_demo():
    design = json.loads((ROOT / "data" / "multidiscipline" / "building_demo.json").read_text())
    rules = json.loads((ROOT / "data" / "discipline_rules.json").read_text())
    clauses = json.loads((ROOT / "data" / "discipline_clause_bank.json").read_text())
    out = run_multidiscipline_checks(design, rules, clauses)
    disciplines = {f["discipline"] for f in out}
    assert {"fire", "mep", "plumbing", "accessibility", "environmental"} <= disciplines
    # every finding carries a resolvable clause
    assert all(f.get("clause", {}).get("reference") for f in out)


def test_service_integration_grounded():
    from src.traceable_copilot.engine_service import review_drawing
    r = review_drawing(str(ROOT / "data" / "multidiscipline" / "building_demo.json"),
                       explainer_backend="deterministic")
    disc = r["summary"]["disciplines"]
    for d in ("fire", "mep", "plumbing", "accessibility", "environmental"):
        assert d in disc and disc[d]["total"] > 0
    fire_fail = next(f for f in r["findings"]
                     if f.get("discipline") == "fire" and f["status"] == "fail")
    assert fire_fail["explanation"]["citations"]
