"""Drawing Intelligence Layer: vector/raster classification, optional-OCR
fail-closed behaviour, symbol candidates, the scale gate, anchors, and the
drawing-level diff. Boundary under test throughout: candidates are candidates,
refusals are explicit, and nothing dimensional is final on an unconfirmed
scale."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.traceable_copilot import drawing_intelligence as di

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def vector_pdf(tmp_path):
    """A real vector PDF: title text, a scale statement in the title-block
    zone, and taggable labels (door D01, grid A, column C1)."""
    from reportlab.pdfgen import canvas
    p = tmp_path / "plan.pdf"
    c = canvas.Canvas(str(p), pagesize=(595, 842))
    c.drawString(60, 800, "GROUND FLOOR PLAN")
    c.drawString(80, 700, "D01")
    c.drawString(200, 700, "C1")
    c.drawString(300, 700, "EXIT")
    c.drawString(400, 60, "SCALE 1:100")   # bottom 20% => title_block
    c.showPage()
    c.save()
    return str(p)


@pytest.fixture()
def raster_pdf(tmp_path):
    """An image-only PDF page: no character objects at all."""
    from PIL import Image
    from reportlab.pdfgen import canvas
    img = tmp_path / "scan.png"
    Image.new("RGB", (500, 700), (240, 240, 240)).save(img)
    p = tmp_path / "scan.pdf"
    c = canvas.Canvas(str(p), pagesize=(595, 842))
    c.drawImage(str(img), 0, 0, width=595, height=842)
    c.showPage()
    c.save()
    return str(p)


def test_1_vector_text_extraction_with_anchors_and_scale(vector_pdf):
    res = di.analyze_pdf(vector_pdf)
    assert res["classification"]["overall"] == "vector_text"
    # scale statement found, located in the title-block zone
    sc = res["scale_candidates"]
    assert sc and sc[0]["statement"].endswith("1:100")
    assert sc[0]["source"] == "title_block"
    # symbol candidates carry anchors and the honest candidate warning
    cands = {c["candidate_type"]: c for c in res["symbol_candidates"]}
    assert "door" in cands and cands["door"]["label"] == "D01"
    a = cands["door"]["anchor"]
    assert a["page"] == 1 and a["x"] > 0 and a["y"] > 0
    assert "requires human confirmation" in " ".join(
        cands["door"]["extraction"]["warnings"])
    assert cands["door"]["extraction"]["confidence"] == "medium"


def test_2_raster_page_is_refused_not_guessed(raster_pdf, monkeypatch):
    monkeypatch.setattr(di, "ocr_available", lambda: False)
    res = di.analyze_pdf(raster_pdf)
    assert res["classification"]["overall"] == "raster"
    assert res["refused_pages"] and res["refused_pages"][0]["page"] == 1
    assert "cannot be read" in res["refused_pages"][0]["reason"]
    # fail closed: no words, no candidates, no phantom model
    assert not res["pages"] and not res["symbol_candidates"]


def test_3_ocr_unavailable_and_low_confidence_both_fail_closed(raster_pdf,
                                                               monkeypatch):
    monkeypatch.setattr(di, "ocr_available", lambda: False)
    out = di._ocr_page(raster_pdf, 1)
    assert out["usable"] is False and "not installed" in out["reason"]
    # simulate OCR present but unreliable: the threshold refuses it
    monkeypatch.setattr(di, "ocr_available", lambda: True)
    monkeypatch.setattr(di, "_ocr_page", lambda p, n: {
        "usable": False, "confidence": 31.0, "words": [],
        "reason": f"OCR mean word confidence 31.0 below the "
                  f"{di.OCR_MIN_CONFIDENCE} threshold — refusing to build a "
                  f"model from unreliable text"})
    res = di.analyze_pdf(raster_pdf)
    assert res["refused_pages"]
    assert "refusing" in res["refused_pages"][0]["reason"]


def test_4_low_confidence_extraction_still_downgrades_findings(tmp_path):
    """The ledger integration is the reuse path: a candidate-grade object
    downgrades the findings that ride on it (proven end-to-end already;
    re-asserted here for the drawing layer's confidence values)."""
    from src.traceable_copilot.engine_service import review_drawing
    d = {"project": {"name": "x"},
         "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0,
                    "width_m": 5.0, "length_m": 8.0, "doors": ["D1"]}],
         "doors": [{"id": "D1", "width_m": 0.7, "connects": ["R1", "outside"],
                    "is_egress": True,
                    "extraction": {"confidence": "low",
                                   "method": "symbol-pattern candidate",
                                   "layer": "p1"}}]}
    p = tmp_path / "cand.json"
    p.write_text(json.dumps(d))
    r = review_drawing(str(p), explainer_backend="deterministic")
    f = next(x for x in r["findings"] if x["rule_id"] == "EG-R001")
    assert f["extraction_reliability"] == "insufficient"
    assert f["human_reviewer_required"] is True
    # and the anchor flowed through the ledger onto the finding
    assert f["source_anchor"]["page_or_layer"] == "p1"


def test_5_unconfirmed_scale_gates_dimensional_checks(tmp_path):
    from src.traceable_copilot.engine_service import review_drawing
    d = {"project": {"name": "x"},
         "rooms": [{"id": "R2", "use": "office", "area_m2": 2.0,
                    "width_m": 1.0, "length_m": 2.0}],
         "scale_state": {"status": "unconfirmed", "source": "none",
                         "statement": None}}
    p = tmp_path / "unscaled.json"
    p.write_text(json.dumps(d))
    r = review_drawing(str(p), explainer_backend="deterministic")
    gate = next(f for f in r["findings"]
                if f["rule_id"] == "DRW-SCALE-UNCONFIRMED")
    assert gate["severity"] == "High"
    assert gate["calculation"]["dimensional_findings_affected"] >= 1
    dim = next(f for f in r["findings"]
               if str(f["rule_id"]).startswith("DIM-"))
    assert dim["dimensional_result_final"] is False
    assert dim["scale_dependent"] is True
    assert dim["human_reviewer_required"] is True
    # manual confirmation restores finality and removes the gate finding
    r2 = review_drawing(str(p), explainer_backend="deterministic",
                        scale_confirmation={"statement": "1:100",
                                            "confirmed_by": "G. Rizkallah"})
    assert not any(f["rule_id"] == "DRW-SCALE-UNCONFIRMED"
                   for f in r2["findings"])
    dim2 = next(f for f in r2["findings"]
                if str(f["rule_id"]).startswith("DIM-"))
    assert "dimensional_result_final" not in dim2


def test_6_drawing_diff_catches_added_deleted_moved_and_suspect(tmp_path):
    prev = {"rooms": [{"id": "R1", "position": {"x": 0, "y": 0}},
                      {"id": "R2", "position": {"x": 5, "y": 5}}],
            "doors": [{"id": "D1", "position": {"x": 1, "y": 1},
                       "width_m": 0.9}]}
    curr = {"rooms": [{"id": "R1", "position": {"x": 3.0, "y": 0}},   # moved
                      {"id": "R3", "position": {"x": 9, "y": 9}}],    # added
            "doors": [{"id": "D1", "position": {"x": 1, "y": 1},
                       "width_m": 1.2}]}                              # modified
    dd = di.diff_drawings(prev, curr)
    assert {x["id"] for x in dd["added"]} == {"R3"}
    assert {x["id"] for x in dd["deleted"]} == {"R2"}
    assert dd["moved"][0]["id"] == "R1" and dd["moved"][0]["to"] == (3.0, 0.0)
    assert dd["modified"][0] == {"collection": "doors", "id": "D1",
                                 "fields": ["width_m"]}
    assert dd["extraction_suspect_environment"] is False
    # suspect environment: refused pages in the current extraction
    curr2 = dict(curr)
    curr2["_drawing_intelligence"] = {"refused_pages": [{"page": 2}]}
    dd2 = di.diff_drawings(prev, curr2)
    assert dd2["extraction_suspect_environment"] is True
    assert all(x["extraction_suspect"] for x in dd2["deleted"])
    # and the revision delta classifies disappearance as extraction failure
    from src.traceable_copilot.revision_delta import compute_revision_delta
    prev_rev = {"findings": [{"rule_id": "DIM-R001", "status": "warning",
                              "element": {"id": "R2", "type": "room"},
                              "severity": "warning"}],
                "design": prev}
    curr_rev = {"findings": [], "design": curr2}
    delta = compute_revision_delta(prev_rev, curr_rev)
    hit = delta["disappeared_classified"][0]
    assert hit["classification"] == "not_verifiable_extraction_failure"
    assert "fix the extraction" in hit["note"]
    assert delta["delta_summary"]["extraction_failures"] == 1


def test_7_source_anchors_appear_in_findings_and_report(tmp_path):
    from src.traceable_copilot.engine_service import review_drawing
    from src.traceable_copilot.report import build_markdown_report
    d = {"project": {"name": "anchor demo"},
         "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0,
                    "width_m": 5.0, "length_m": 8.0, "doors": ["D1"]}],
         "doors": [{"id": "D1", "width_m": 0.7, "connects": ["R1", "outside"],
                    "is_egress": True,
                    "extraction": {"confidence": "low", "layer": "A-DOOR-p1",
                                   "location": {"x": 80.0, "y": 700.0}}}]}
    p = tmp_path / "anchored.json"
    p.write_text(json.dumps(d))
    r = review_drawing(str(p), explainer_backend="deterministic")
    f = next(x for x in r["findings"] if x["rule_id"] == "EG-R001")
    assert f["source_anchor"]["page_or_layer"] == "A-DOOR-p1"
    assert f["source_anchor"]["location"] == {"x": 80.0, "y": 700.0}
    # dashboard rollup counts the anchored object
    assert r["summary"]["extraction"]["anchored_objects"] >= 1
    md = build_markdown_report(r["design"], r["findings"],
                               summary=r["summary"])
    assert "Extraction Confidence" in md   # the section that carries locators
