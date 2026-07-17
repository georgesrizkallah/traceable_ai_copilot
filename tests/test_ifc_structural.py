"""Tests for structural member extraction from IFC (BIM auto-ingestion)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("ifcopenshell")

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "structural" / "water_tank_bim.ifc"


def _build_fixture_if_missing():
    if FIXTURE.exists():
        return
    import subprocess
    import sys
    subprocess.run([sys.executable, "build_ifc_fixture.py"], cwd=ROOT, check=True)


@pytest.fixture(scope="module")
def design():
    _build_fixture_if_missing()
    from src.traceable_copilot.ifc_extractor import extract_design_from_ifc
    return extract_design_from_ifc(str(FIXTURE))


def test_members_extracted_with_real_dimensions(design):
    members = {m["id"]: m for m in design["members"]}
    assert len(members) == 3
    wall = members["WALL-1"]
    assert wall["type"] == "wall"
    assert wall["thickness_mm"] == 300.0          # 0.30 m -> 300 mm (unit scaling correct)
    assert wall["cover_mm"] == 45.0
    assert wall["water_retaining"] is True
    assert wall["reinforcement"]["main_bar_dia_mm"] == 16.0
    assert wall["reinforcement"]["bar_spacing_mm"] == 150.0


def test_materials_and_exposure_promoted_to_project(design):
    proj = design["project"]
    assert proj["concrete"]["fck_mpa"] == 35.0
    assert proj["exposure_class"] == "XD2"
    assert proj["structure_type"] == "water_tank"


def test_reinforcing_mesh_path(design):
    slab = next(m for m in design["members"] if m["id"] == "BASE-SLAB-1")
    assert slab["type"] == "base_slab"
    assert slab["reinforcement"]["source"] == "IfcReinforcingMesh"
    assert slab["reinforcement"]["main_bar_dia_mm"] == 20.0


def test_waterstop_joint_extracted(design):
    wall = next(m for m in design["members"] if m["id"] == "WALL-1")
    joint = wall["joints"][0]
    assert joint["waterstop"] is True
    assert joint["waterstop_height_above_base_mm"] == 100.0
    assert joint["kicker_height_mm"] == 150.0


def test_beam_span_and_support(design):
    beam = next(m for m in design["members"] if m["id"] == "ROOF-BEAM-1")
    assert beam["span_mm"] == 8000.0
    assert beam["support_condition"] == "simply_supported"


def test_bim_model_flows_through_structural_engine():
    _build_fixture_if_missing()
    from src.traceable_copilot.engine_service import review_drawing
    r = review_drawing(str(FIXTURE), explainer_backend="deterministic")
    disc = r["summary"]["disciplines"]
    assert "structural" in disc and disc["structural"]["total"] > 0
    # the under-cover wall for XD2 exposure is caught from the auto-extracted model
    cover = next((f for f in r["findings"] if f["rule_id"] == "ST-COVER-EXPOSURE"
                  and f.get("element", {}).get("id") == "WALL-1"), None)
    assert cover is not None and cover["status"] == "fail"
    assert cover["explanation"]["citations"]
