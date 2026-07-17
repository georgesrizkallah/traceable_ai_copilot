"""Tests for drawing ingestion (DXF / PDF / JSON / image) and the review service."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.traceable_copilot.drawing_ingest import (
    ingest_drawing,
    infer_use,
    supported_extensions,
)
from src.traceable_copilot.engine_service import review_drawing

ROOT = Path(__file__).resolve().parents[1]
DXF = ROOT / "data" / "drawings" / "shop_drawing_demo.dxf"
PDF = ROOT / "data" / "drawings" / "plan_view_demo.pdf"


def test_supported_extensions_cover_core_formats():
    exts = supported_extensions()
    for required in (".dxf", ".pdf", ".ifc", ".json"):
        assert required in exts


def test_infer_use_keywords():
    assert infer_use("OFFICE 101") == "office"
    assert infer_use("classroom A") == "classroom"
    assert infer_use("CORR-1") == "corridor"
    assert infer_use("random label") == "habitable"


@pytest.mark.skipif(not DXF.exists(), reason="DXF fixture missing")
def test_dxf_ingestion_rooms_doors_and_units():
    design = ingest_drawing(str(DXF))
    rooms = {r["id"]: r for r in design["rooms"]}
    # Millimetre drawing scaled to metres: 6x5 office = 30 m^2.
    office = next(r for r in design["rooms"] if r["use"] == "office")
    assert office["area_m2"] == pytest.approx(30.0, abs=0.5)
    # Narrow 2 m store present.
    assert any(abs((r["width_m"] or 0) - 2.0) < 0.1 for r in design["rooms"])
    # Two doors detected; the 0.7 m egress door exists.
    doors = design["doors"]
    assert len(doors) == 2
    assert any(abs((d["width_m"] or 0) - 0.7) < 0.05 for d in doors)
    assert design["ingestion"]["format"] == "dxf"


def test_dxf_explicit_scale_override(tmp_path):
    import ezdxf

    doc = ezdxf.new("R2010", units=0)  # unitless -> would assume mm
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (4, 0), (4, 3), (0, 3)], close=True)
    p = tmp_path / "metres.dxf"
    doc.saveas(str(p))
    # Tell the ingester the drawing is already in metres.
    design = ingest_drawing(str(p), scale_m_per_unit=1.0)
    assert design["rooms"][0]["area_m2"] == pytest.approx(12.0)
    assert design["ingestion"]["scale_m_per_unit"] == pytest.approx(1.0)


@pytest.mark.skipif(not PDF.exists(), reason="PDF fixture missing")
def test_pdf_ingestion_requires_scale_then_extracts():
    with pytest.raises(ValueError):
        ingest_drawing(str(PDF))  # no scale -> explicit error
    design = ingest_drawing(str(PDF), scale_m_per_unit=0.05)
    assert design["ingestion"]["format"] == "pdf_vector"
    assert design["ingestion"]["rooms_detected"] >= 1


def test_json_design_case_passthrough(tmp_path):
    case = json.loads((ROOT / "data" / "cases" / "case_01_compliant_small_office.json").read_text())
    p = tmp_path / "case.json"
    p.write_text(json.dumps(case))
    design = ingest_drawing(str(p))
    assert design["ingestion"]["format"] == "design_case_json"
    assert design["rooms"] == case["rooms"]


def test_image_ingestion_is_honest_stub(tmp_path):
    from PIL import Image

    img = tmp_path / "plan.png"
    Image.new("RGB", (32, 32), "white").save(img)
    design = ingest_drawing(str(img))
    assert design["ingestion"]["format"] == "image"
    assert design["ingestion"]["confidence"] == "none"
    assert design["rooms"] == []
    assert any("vision" in w.lower() for w in design["ingestion"]["warnings"])


def test_unsupported_extension_raises(tmp_path):
    p = tmp_path / "thing.xyz"
    p.write_text("nope")
    with pytest.raises(ValueError):
        ingest_drawing(str(p))


@pytest.mark.skipif(not DXF.exists(), reason="DXF fixture missing")
def test_review_service_end_to_end(tmp_path):
    result = review_drawing(str(DXF), out_dir=str(tmp_path / "out"))
    assert result["summary"]["fail"] >= 1
    # Each finding carries a cited clause and a grounded explanation.
    f = next(x for x in result["findings"] if x["status"] == "fail")
    assert f["clause"]["reference"]
    assert f["explanation"]["citations"]
    assert f["explanation"]["generation_backend"] == "deterministic_template"
    # Report bundle written.
    for kind in ("markdown", "html", "json"):
        assert Path(result["reports"][kind]).exists()
