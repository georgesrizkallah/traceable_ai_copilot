"""Tests for the cross-discipline coordination engine."""

from __future__ import annotations

import json
from pathlib import Path

from src.traceable_copilot.coordination_checks import run_coordination_checks

ROOT = Path(__file__).resolve().parents[1]


def _by(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def test_empty_design_no_coordination():
    assert run_coordination_checks({}, []) == []


def test_door_egress_and_accessibility_conflict():
    design = {"doors": [{"id": "D1", "width_m": 0.82, "is_egress": True, "on_accessible_route": True},
                        {"id": "D2", "width_m": 1.0, "is_egress": True, "on_accessible_route": True}]}
    out = _by(run_coordination_checks(design, []), "COORD-DOOR-EGRESS-ACCESS")
    res = {f["element"]["id"]: f["status"] for f in out}
    assert res["D1"] == "fail" and res["D2"] == "pass"
    f = next(f for f in out if f["element"]["id"] == "D1")
    assert set(f["disciplines_involved"]) == {"fire", "accessibility"}


def test_sprinkler_requires_water_supply():
    design = {"project": {"systems": {"sprinklered": True}}}
    out = _by(run_coordination_checks(design, []), "COORD-SPRINKLER-WATER")
    assert out and out[0]["status"] == "fail"
    design2 = {"project": {"systems": {"sprinklered": True, "water_supply_lpm": 1800}}}
    out2 = _by(run_coordination_checks(design2, []), "COORD-SPRINKLER-WATER")
    assert out2 and out2[0]["status"] == "pass"


def test_equipment_load_exceeds_panel():
    design = {"systems": {"panel_kva": 100, "equipment": [{"id": "A", "load_kw": 80},
                                                          {"id": "B", "load_kw": 60}]}}
    out = _by(run_coordination_checks(design, []), "COORD-MEP-EQUIPMENT-LOAD")
    assert out and out[0]["status"] == "fail"   # 140 kW / 0.9 = 155 kVA > 100


def test_duct_fire_damper_required_when_crossing_compartment():
    design = {"systems": {"ducts": [{"id": "S1", "crosses_compartment": True, "fire_damper": False},
                                    {"id": "S2", "crosses_compartment": True, "fire_damper": True}]}}
    findings = [{"rule_id": "FIRE-COMPARTMENT-AREA", "status": "warning"}]
    out = {f["element"]["id"]: f["status"]
           for f in _by(run_coordination_checks(design, findings), "COORD-DUCT-FIRE-DAMPER")}
    assert out["S1"] == "fail" and out["S2"] == "pass"


def test_fire_compartment_needs_rated_structure():
    design = {"members": [{"type": "wall", "id": "W1"}]}   # no fire rating declared
    findings = [{"rule_id": "FIRE-COMPARTMENT-AREA", "status": "warning"}]
    out = _by(run_coordination_checks(design, findings), "COORD-FIRE-STRUCT-COMPARTMENT")
    assert out and out[0]["status"] == "warning"
    assert set(out[0]["disciplines_involved"]) == {"fire", "structural"}


def test_service_integration_includes_coordination():
    from src.traceable_copilot.engine_service import review_drawing
    r = review_drawing(str(ROOT / "data" / "multidiscipline" / "building_demo.json"),
                       explainer_backend="deterministic")
    disc = r["summary"]["disciplines"]
    assert "coordination" in disc and disc["coordination"]["total"] >= 4
    # the egress+accessible conflict is present and explained
    conflict = next(f for f in r["findings"]
                    if f["rule_id"] == "COORD-DOOR-EGRESS-ACCESS" and f["status"] == "fail")
    assert "conflict" in conflict and conflict["disciplines_involved"]
