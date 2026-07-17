"""Tests for the advanced/multimodal layer: vision ingestion, plan rendering,
project persistence, and the per-review findings PDF. All offline (vision uses a
mocked transport; no network or API key required)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from src.traceable_copilot.drawing_ingest import ingest_image
from src.traceable_copilot.engine_service import review_drawing
from src.traceable_copilot.plan_render import render_plan, worst_severity_by_element
from src.traceable_copilot.project_store import ProjectStore
from src.traceable_copilot.report_pdf import build_findings_pdf
from src.traceable_copilot.rule_engine import run_checks, summarize_findings
from src.traceable_copilot.vision_ingest import (
    VisionConfig,
    VisionUnavailable,
    _parse_schedule,
    _schedule_to_design,
    extract_design_from_image,
)

ROOT = Path(__file__).resolve().parents[1]
DXF = ROOT / "data" / "drawings" / "shop_drawing_demo.dxf"

FAKE_SCHEDULE = json.dumps({
    "rooms": [
        {"id": "R1", "name": "Office 101", "use": "office", "area_m2": 30.0, "width_m": 5.0,
         "measurement_basis": "read_from_label"},
        {"id": "R2", "name": "Store", "use": "retail", "area_m2": 10.0, "width_m": 2.0,
         "measurement_basis": "estimated_from_scale"},
    ],
    "doors": [{"id": "D1", "width_m": 0.70, "is_egress": True, "measurement_basis": "estimated_from_scale"}],
    "occupant_load": 22, "overall_confidence": "medium", "notes": ["Read scale bar at 1:100"],
})


def _png(tmp_path):
    from PIL import Image
    p = tmp_path / "plan.png"
    Image.new("RGB", (64, 48), "white").save(p)
    return str(p)


# ---- vision ----------------------------------------------------------------
def test_vision_disabled_raises_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(VisionUnavailable):
        extract_design_from_image(_png(tmp_path), config=VisionConfig(api_key=None))


def test_vision_schedule_parse_and_convert():
    schedule = _parse_schedule("```json\n" + FAKE_SCHEDULE + "\n```")
    design = _schedule_to_design("plan.png", schedule)
    assert design["ingestion"]["format"] == "vision_image"
    assert design["ingestion"]["confidence"] == "medium"
    r2 = next(r for r in design["rooms"] if r["id"] == "R2")
    assert r2["source"] == "vision_estimated"
    assert r2["measurement_basis"] == "estimated_from_scale"


def test_vision_extraction_through_engine(tmp_path):
    with mock.patch("src.traceable_copilot.vision_ingest._call_vision", return_value=FAKE_SCHEDULE):
        design = extract_design_from_image(_png(tmp_path), config=VisionConfig(api_key="k"))
    rules = json.loads((ROOT / "data" / "rules.json").read_text())
    occ = json.loads((ROOT / "data" / "occupancy_profiles.json").read_text())
    summary = summarize_findings(run_checks(design, rules, occupancy_profile=occ))
    # The 0.7 m door and the 2 m room should drive at least one failure.
    assert summary["fail"] >= 1


def test_image_fallback_when_vision_disabled(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    design = ingest_image(_png(tmp_path), use_vision=True)
    assert design["ingestion"]["format"] == "image"
    assert design["ingestion"]["confidence"] == "none"


# ---- plan rendering --------------------------------------------------------
def test_worst_severity_by_element():
    findings = [
        {"element": {"type": "door", "id": "D2"}, "status": "warning"},
        {"element": {"type": "door", "id": "D2"}, "status": "fail"},
        {"element": {"type": "room", "id": "R1"}, "status": "info"},
    ]
    worst = worst_severity_by_element(findings)
    assert worst[("door", "D2")] == "fail"
    assert worst[("room", "R1")] == "info"


@pytest.mark.skipif(not DXF.exists(), reason="DXF fixture missing")
def test_render_plan_geometry_mode(tmp_path):
    result = review_drawing(str(DXF))
    out = tmp_path / "plan.png"
    render_plan(result["design"], result["findings"], str(out))
    assert out.exists() and out.stat().st_size > 1000


def test_render_plan_schematic_mode(tmp_path):
    design = {"project": {"name": "schedule"},
              "rooms": [{"id": "R1", "name": "Office", "use": "office", "area_m2": 30.0, "width_m": 5.0},
                        {"id": "R2", "name": "Store", "use": "retail", "area_m2": 10.0, "width_m": 2.0}],
              "doors": [{"id": "D1", "width_m": 0.7, "connects": ["R2"], "is_egress": True}], "exits": []}
    out = tmp_path / "schematic.png"
    render_plan(design, [], str(out))
    assert out.exists() and out.stat().st_size > 1000


# ---- project store ---------------------------------------------------------
def test_project_store_crud_and_portfolio(tmp_path):
    store = ProjectStore(tmp_path / "db.sqlite")
    pid = store.get_or_create_project("Tower A")
    assert store.get_or_create_project("Tower A") == pid  # idempotent
    result = review_drawing(str(DXF)) if DXF.exists() else {
        "project": {"name": "x"}, "summary": {"fail": 2, "warning": 1, "max_risk_score": 90, "total_risk_score": 120,
                                              "finding_count": 3}, "ingestion": {"format": "dxf"}, "findings": []}
    store.add_review(pid, result)
    store.add_review(pid, result)
    assert len(store.list_reviews(pid)) == 2
    port = store.portfolio()
    assert port["project_count"] == 1
    assert port["total_reviews"] == 2
    assert port["total_open_failures"] >= 1


def test_project_store_get_review_roundtrip(tmp_path):
    store = ProjectStore(tmp_path / "db.sqlite")
    pid = store.create_project("P")
    result = {"project": {"name": "d"}, "summary": {"fail": 1}, "ingestion": {"format": "dxf"},
              "findings": [{"finding_id": "F-001"}], "design": {"rooms": [], "doors": [], "exits": []}}
    rid = store.add_review(pid, result)
    fetched = store.get_review(rid)
    assert fetched["findings"][0]["finding_id"] == "F-001"


# ---- findings PDF ----------------------------------------------------------
@pytest.mark.skipif(not DXF.exists(), reason="DXF fixture missing")
def test_findings_pdf_builds(tmp_path):
    result = review_drawing(str(DXF))
    out = tmp_path / "report.pdf"
    build_findings_pdf(result, str(out))
    assert out.exists() and out.stat().st_size > 2000


def test_review_service_emits_full_report_bundle(tmp_path):
    if not DXF.exists():
        pytest.skip("DXF fixture missing")
    result = review_drawing(str(DXF), out_dir=str(tmp_path / "out"))
    reports = result["reports"]
    for kind in ("markdown", "html", "json", "plan_png", "pdf"):
        assert kind in reports and Path(reports[kind]).exists()
