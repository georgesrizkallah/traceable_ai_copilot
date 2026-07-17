"""Global Structural System Screening: eight benchmark scenarios from the
module brief, plus integration (ownership, contract, register, report). The
screening is conceptual and fail-closed: it never passes a building, never
computes behaviour, and every finding requires human structural review."""
from __future__ import annotations

from pathlib import Path

from src.traceable_copilot.structural_global import screen_global_structure

ROOT = Path(__file__).resolve().parents[1]


def _complete_frame():
    """Scenario 1 baseline: a simple declared frame, both lateral directions,
    diaphragm, combinations, reactions, stability and robustness stated."""
    return {
        "structural_system": {"gravity": "RC frame", "lateral": "RC cores + walls",
                              "materials": "RC", "diaphragm": "rigid RC slabs",
                              "foundation_strategy": "pads"},
        "storeys": [{"id": "L0"}, {"id": "L1"}],
        "vertical_elements": [
            {"id": "C1", "type": "column", "storey": "L1", "supported_by": "C0",
             "position": {"x": 3, "y": 3}},
            {"id": "C0", "type": "column", "storey": "L0",
             "supported_by": "foundation", "position": {"x": 3, "y": 3}}],
        "horizontal_elements": [{"id": "B1", "type": "beam", "storey": "L1"}],
        "lateral_elements": [
            {"id": "W1", "direction": "X", "storey": "L0", "length_m": 4,
             "position": {"x": 5, "y": 1}},
            {"id": "W2", "direction": "Y", "storey": "L0", "length_m": 4,
             "position": {"x": 1, "y": 5}},
            {"id": "W3", "direction": "X", "storey": "L1", "length_m": 4,
             "position": {"x": 5, "y": 9}},
            {"id": "W4", "direction": "Y", "storey": "L1", "length_m": 4,
             "position": {"x": 9, "y": 5}}],
        "plan_extent": {"x_m": 10, "y_m": 10},
        "diaphragms": [{"id": "D1", "type": "rigid"}],
        "load_cases": ["dead", "live", "wind", "seismic"],
        "load_combinations": ["EN 1990 6.10"],
        "reactions": [{"support": "C0", "N_kN": 400}],
        "stability_assumptions": {"effective_lengths": "braced, 1.0L",
                                  "second_order_considered": True},
        "robustness_basis": "horizontal ties per demonstration profile",
        "drift_criteria": "h/500", "deflection_criteria": "L/250",
        "design_basis": {"occupancy_classification": "office"},
    }


def test_scenario_1_complete_frame_has_no_high_risk_flags():
    findings, summary = screen_global_structure(_complete_frame())
    assert summary["applicable"]
    assert not [f for f in findings if f["severity"] == "High"], \
        [(f["rule_id"], f["severity"]) for f in findings]
    # and nothing claims safety: no 'pass' status exists in this rule family
    assert all(f["status"] in ("info", "warning") for f in findings)


def test_scenario_2_missing_lateral_system_is_high():
    d = _complete_frame()
    d.pop("lateral_elements"); d["structural_system"].pop("lateral")
    findings, _ = screen_global_structure(d)
    f = next(x for x in findings if x["rule_id"] == "STR-GLOBAL-LATERAL-SYSTEM-MISSING")
    assert f["severity"] == "High" and f["finding_type"] == "missing_information"
    assert f["human_reviewer_required"] is True


def test_scenario_3_floating_vertical_is_high():
    d = _complete_frame()
    d["vertical_elements"].append({"id": "C9", "type": "column", "storey": "L1",
                                   "supported_by": None})
    findings, _ = screen_global_structure(d)
    f = next(x for x in findings if x["rule_id"] == "STR-GLOBAL-GRAVITY-PATH-GAP"
             and x["element"]["id"] == "C9")
    assert f["severity"] == "High"
    assert "floating" in f["explanation"]["answer"]


def test_scenario_4_transfer_without_reaction_basis():
    d = _complete_frame()
    d["transfer_elements"] = [{"id": "TB1", "type": "transfer_beam",
                               "storey": "L1", "reactions_available": False}]
    findings, _ = screen_global_structure(d)
    f = next(x for x in findings if x["rule_id"] == "STR-GLOBAL-TRANSFER-RISK"
             and x["element"]["id"] == "TB1")
    assert f["severity"] == "High" and f["finding_type"] == "requires_review"


def test_scenario_5_missing_diaphragm_assumption():
    d = _complete_frame()
    d.pop("diaphragms"); d["structural_system"].pop("diaphragm")
    findings, _ = screen_global_structure(d)
    f = next(x for x in findings if x["rule_id"] == "STR-GLOBAL-DIAPHRAGM-MISSING")
    assert f["severity"] == "Medium" and f["finding_type"] == "missing_information"


def test_scenario_6_missing_load_combinations():
    d = _complete_frame()
    d.pop("load_combinations"); d["load_cases"] = ["dead", "live"]
    findings, _ = screen_global_structure(d)
    f = next(x for x in findings if x["rule_id"] == "STR-GLOBAL-COMBINATION-MISSING")
    assert f["severity"] == "Medium"
    assert "wind" in f["calculation"]["cases_missing"]
    assert "seismic" in f["calculation"]["cases_missing"]


def test_scenario_7_soft_storey_conceptual_risk():
    d = _complete_frame()
    # ground storey keeps one short wall; storey above keeps full walls
    d["lateral_elements"] = [
        {"id": "W1", "direction": "X", "storey": "L0", "length_m": 1.0,
         "position": {"x": 5, "y": 5}},
        {"id": "W2", "direction": "Y", "storey": "L0", "length_m": 1.0,
         "position": {"x": 5, "y": 5}},
        {"id": "W3", "direction": "X", "storey": "L1", "length_m": 6.0,
         "position": {"x": 5, "y": 5}},
        {"id": "W4", "direction": "Y", "storey": "L1", "length_m": 6.0,
         "position": {"x": 5, "y": 5}}]
    findings, _ = screen_global_structure(d)
    f = next(x for x in findings if x["rule_id"] == "STR-GLOBAL-SOFT-STORY-RISK")
    assert f["finding_type"] == "requires_review" and f["severity"] == "High"
    assert "proxy" in f["explanation"]["answer"]  # honesty: not a stiffness calc


def test_scenario_8_no_global_data_yields_missing_information_not_pass():
    """A legacy schedule with structural members but no extended schema and no
    declarations: the screening reports gaps — it never passes by silence."""
    d = {"members": [{"id": "C1", "type": "column"}, {"id": "B1", "type": "beam"}]}
    findings, summary = screen_global_structure(d)
    rules = {f["rule_id"] for f in findings}
    assert "STR-GLOBAL-SYSTEM-MISSING" in rules
    assert "STR-GLOBAL-LATERAL-SYSTEM-MISSING" in rules
    assert all(f["status"] in ("info", "warning") for f in findings)
    assert all(f["human_reviewer_required"] for f in findings)
    assert summary["applicable"] is True
    # torsion eccentricity fires when declared geometry is one-sided
    d2 = _complete_frame()
    for e in d2["lateral_elements"]:
        e["position"] = {"x": 9.5, "y": 9.5}
    torsion = [f for f, in zip(screen_global_structure(d2)[0],)
               if f["rule_id"] == "STR-GLOBAL-TORSION-RISK"]
    assert torsion and torsion[0]["calculation"]["eccentricity_ratio"] > 0.15


def test_integration_ownership_contract_register_and_report():
    from src.traceable_copilot.engine_service import review_drawing
    from src.traceable_copilot.review_panel import owner_of, run_panel
    from src.traceable_copilot.finding_contract import validate_finding
    from src.traceable_copilot.report import build_markdown_report
    r = review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                       explainer_backend="deterministic")
    sg = [f for f in r["findings"] if f["rule_id"].startswith("STR-GLOBAL")]
    assert sg
    for f in sg:
        assert owner_of(f["rule_id"]) == "structural_analysis"
        assert validate_finding(f) == [], validate_finding(f)
    rep = run_panel(r)["specialist_reports"]["structural_analysis"]
    assert any(x["rule_id"].startswith("STR-GLOBAL") for x in rep["findings"])
    # register carries the screening's honesty assumption
    assert any("conceptual screening only" in e["assumption_text"]
               for e in r["assumption_register"]["entries"])
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "## Global Structural System Screening" in md
    assert "no global analysis" in md and "Recommended next steps" in md
    # scope matrix row reflects the new pack
    row = next(x for x in r["scope_matrix"]["rows"]
               if x["discipline"] == "Structural Analysis")
    assert "STR-GLOBAL-*" in row["implemented_rule_packs"]
