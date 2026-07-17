"""Consolidated-scorecard and end-to-end integration tests.

These turn the product's headline claims into enforced thresholds, and prove the
whole pipeline composes from BIM input through every engine, coordination, the ML
feature path and the report data.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.traceable_copilot.evaluation_harness import run_full_evaluation

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def scorecard():
    # include_performance=False: these tests assert benchmark thresholds,
    # discipline coverage, grounding and profile overlay — none of which use
    # the performance block. Running the volatile latency/scaling timing here
    # is pointless and can stall on a constrained machine, so it is disabled
    # (consistent with the reproducibility path in reproduce.py).
    return run_full_evaluation(write=False, include_performance=False)


def test_benchmark_meets_published_thresholds(scorecard):
    b = scorecard["architectural_benchmark"]
    assert b["rule_recall"] >= 0.95
    assert b["rule_precision"] >= 0.90
    assert b["case_count"] == 10


def test_all_disciplines_covered(scorecard):
    expected = {"architectural", "structural", "water_retaining", "fire", "mep",
                "plumbing", "accessibility", "environmental", "coordination"}
    assert expected <= set(scorecard["disciplines_covered"])


def test_every_finding_is_grounded(scorecard):
    for name, d in scorecard["demos"].items():
        if "grounded_fraction" in d:
            assert d["grounded_fraction"] == 1.0, f"{name} has ungrounded findings"


def test_profile_overlay_is_recorded(scorecard):
    assert scorecard["demos"]["multidiscipline_ibc"]["code_profile"] == "ibc_based_demo"


def test_end_to_end_bim_to_report():
    """BIM model -> all engines -> coordination -> grounded findings -> report data."""
    ifc = ROOT / "data" / "structural" / "water_tank_bim.ifc"
    if not ifc.exists():
        pytest.skip("BIM fixture not built")
    from src.traceable_copilot.engine_service import review_drawing

    r = review_drawing(str(ifc), explainer_backend="deterministic")
    # structural members were auto-extracted and reviewed
    assert r["summary"]["disciplines"].get("structural", {}).get("total", 0) > 0
    # findings carry the full traceability payload
    f = next(f for f in r["findings"] if f["status"] in ("fail", "warning"))
    for key in ("rule_id", "status", "risk_score", "evidence_hash", "explanation"):
        assert key in f
    assert f["explanation"].get("citations") is not None
    # manifest / summary present for the report
    assert "summary" in r and "project" in r


def test_end_to_end_multidiscipline_composition():
    from src.traceable_copilot.engine_service import review_drawing

    r = review_drawing(str(ROOT / "data" / "multidiscipline" / "building_demo.json"),
                       explainer_backend="deterministic")
    disc = r["summary"]["disciplines"]
    # architectural + multi-discipline + coordination all present in one review
    assert {"architectural", "fire", "mep", "accessibility", "coordination"} <= set(disc)
    # coordination findings reference the disciplines they span
    coord = [f for f in r["findings"] if f.get("discipline") == "coordination"]
    assert coord and all("disciplines_involved" in f for f in coord)
