"""Tests for the floor-plan extractor and the LLM-backed grounded explainer.

These run fully offline: the floor-plan tests use pure geometry, and the LLM
tests exercise the deterministic fallback plus the grounding safety gate using
an injected fake transport (no network, no API key required).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from src.traceable_copilot.floorplan_extractor import (
    centroid,
    extract_design_from_floorplan,
    min_width_estimate,
    shoelace_area,
)
from src.traceable_copilot.llm_explainer import (
    LlmConfig,
    LlmGroundedFindingExplainer,
    select_explainer,
)
from src.traceable_copilot.rag_corpus import build_rag_corpus
from src.traceable_copilot.rag_grounding import GroundedFindingExplainer
from src.traceable_copilot.rag_index import build_hybrid_index
from src.traceable_copilot.rule_engine import run_checks, summarize_findings

ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------- #
# Floor-plan geometry
# --------------------------------------------------------------------------- #
def test_shoelace_area_is_order_independent():
    square = [[0, 0], [4, 0], [4, 3], [0, 3]]
    assert shoelace_area(square) == pytest.approx(12.0)
    assert shoelace_area(list(reversed(square))) == pytest.approx(12.0)


def test_min_width_estimate_rectangle():
    # 6 x 2 rectangle -> narrowest span is 2.0
    assert min_width_estimate([[0, 0], [6, 0], [6, 2], [0, 2]]) == pytest.approx(2.0)


def test_centroid_of_square():
    cx, cy = centroid([[0, 0], [2, 0], [2, 2], [0, 2]])
    assert (cx, cy) == pytest.approx((1.0, 1.0))


def test_unit_scaling_mm_to_m():
    plan = {
        "units": "mm",
        "rooms": [{"id": "R1", "use": "office", "polygon": [[0, 0], [6000, 0], [6000, 5000], [0, 5000]]}],
        "doors": [],
        "exits": [],
    }
    design = extract_design_from_floorplan(plan)
    assert design["rooms"][0]["area_m2"] == pytest.approx(30.0)
    assert design["extraction"]["scale_to_metres"] == pytest.approx(0.001)


def test_invalid_units_raise():
    with pytest.raises(ValueError):
        extract_design_from_floorplan({"units": "furlongs", "rooms": [], "doors": [], "exits": []})


def test_door_connectivity_and_egress_from_geometry():
    plan = json.loads((ROOT / "data" / "floorplans" / "floorplan_demo_small_office.json").read_text())
    design = extract_design_from_floorplan(plan)

    rooms = {r["id"]: r for r in design["rooms"]}
    # Narrow store is 2 m wide x 5 m -> 10 m^2, width 2.0
    assert rooms["R2"]["area_m2"] == pytest.approx(10.0)
    assert rooms["R2"]["width_m"] == pytest.approx(2.0)

    doors = {d["id"]: d for d in design["doors"]}
    # Door D2 opening is 0.7 m wide and connects R2 to corridor C1.
    assert doors["D2"]["width_m"] == pytest.approx(0.7)
    assert set(doors["D2"]["connects"]) == {"R2", "C1"}
    # Exit door reaches the exit anchor.
    assert "EXIT-A" in doors["D-EXIT"]["connects"]

    # Egress paths are explicitly flagged as straight-line lower bounds.
    assert design["egress_paths"]
    assert all(p["estimate"] == "straight_line_lower_bound" for p in design["egress_paths"])


def test_extracted_design_runs_through_rule_engine():
    plan = json.loads((ROOT / "data" / "floorplans" / "floorplan_demo_small_office.json").read_text())
    design = extract_design_from_floorplan(plan)
    rules = json.loads((ROOT / "data" / "rules.json").read_text())
    occ = json.loads((ROOT / "data" / "occupancy_profiles.json").read_text())
    findings = run_checks(design, rules, occupancy_profile=occ)
    summary = summarize_findings(findings)
    # The undersized 0.7 m egress door must produce at least one failure.
    assert summary["fail"] >= 1
    door_width_fail = [
        f for f in findings if f.get("check_type") == "min_door_width" and f.get("status") == "fail"
    ]
    assert door_width_fail, "expected the 0.7 m egress door to fail the min door-width check"


# --------------------------------------------------------------------------- #
# LLM grounded explainer
# --------------------------------------------------------------------------- #
def _build_index():
    rules = json.loads((ROOT / "data" / "rules.json").read_text())
    clauses = json.loads((ROOT / "data" / "clause_bank.json").read_text())
    return build_hybrid_index(build_rag_corpus(rules, clauses))


def _sample_finding():
    return {
        "finding_id": "F-001",
        "status": "fail",
        "rule_id": "EG-R001",
        "rule_name": "Minimum egress door clear width",
        "check_type": "min_door_width",
        "clause_reference": "DEMO-EGRESS 4.1",
        "element": {"type": "door", "id": "D2"},
        "measured_value": 0.7,
        "required_value": 0.81,
        "unit": "m",
        "suggested_actions": ["Widen the egress door to meet the configured clear-width minimum."],
        "evidence_hash": "deadbeef",
    }


def test_llm_backend_falls_back_without_key():
    index = _build_index()
    explainer = LlmGroundedFindingExplainer(index, config=LlmConfig(api_key=None))
    out = explainer.explain(_sample_finding())
    assert out["generation_backend"] == "deterministic_template"
    assert out["llm_status"] == "disabled_no_api_key"
    assert out["citations"], "fallback must still attach citations"


def test_select_explainer_auto_is_deterministic_without_key():
    index = _build_index()
    explainer = select_explainer(index, backend="auto", config=LlmConfig(api_key=None))
    assert isinstance(explainer, (LlmGroundedFindingExplainer, GroundedFindingExplainer))
    out = explainer.explain(_sample_finding())
    assert out["citations"]


def test_grounding_gate_rejects_hallucinated_overclaim(monkeypatch):
    """A model answer inventing an unsupported numeric code requirement must be
    rejected by the grounding gate and replaced by the deterministic answer."""
    index = _build_index()
    explainer = LlmGroundedFindingExplainer(
        index, config=LlmConfig(api_key="test-key", unsupported_tolerance=1)
    )

    hallucination = (
        "Per international fire code section 9000, every door must be exactly "
        "1.95 metres wide and painted vermilion. Additionally the sprinkler "
        "flow rate must exceed forty litres per second in all climates."
    )
    monkeypatch.setattr(
        "src.traceable_copilot.llm_explainer._call_anthropic",
        lambda *a, **k: hallucination,
    )
    out = explainer.explain(_sample_finding())
    assert out["generation_backend"] == "deterministic_template"
    assert out["llm_status"] == "rejected_failed_grounding_gate"
    assert out["rejected_llm_unsupported_claims"], "the gate must record what it rejected"


def test_grounding_gate_accepts_grounded_answer(monkeypatch):
    """A faithful answer that cites the retrieved chunk passes the gate."""
    index = _build_index()
    # Find a real chunk id for the egress clause so the citation token is valid.
    hits = index.search("egress door clear width DEMO-EGRESS 4.1 EG-R001", top_k=4)
    chunk_id = hits[0]["chunk"]["chunk_id"]
    grounded = (
        f"The deterministic checker measured a door clear width of 0.70 m against the "
        f"required minimum. The retrieved clause requires adequate egress door clear "
        f"width [{chunk_id}]. Recommended next action: widen the egress door. "
        f"This is a prototype demo profile, not a legal compliance determination."
    )
    explainer = LlmGroundedFindingExplainer(
        index, config=LlmConfig(api_key="test-key", unsupported_tolerance=1)
    )
    monkeypatch.setattr(
        "src.traceable_copilot.llm_explainer._call_anthropic",
        lambda *a, **k: grounded,
    )
    out = explainer.explain(_sample_finding())
    assert out["generation_backend"] == "llm"
    assert out["llm_status"] == "accepted"
    assert out["groundedness_score"] >= 0.5
