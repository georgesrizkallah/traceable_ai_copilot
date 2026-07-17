"""Extraction Confidence and Human Confirmation: the trust keystone. Rules
review the extracted model; this layer makes that dependency visible,
reviewable, and auditable — confirmations lift downgrades, rejections
invalidate, modifications genuinely re-run the rules."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def plan(tmp_path):
    """A JSON design whose door D1 carries an explicit low-confidence
    extraction block — the canonical-model extension point."""
    d = {
        "project": {"name": "extraction demo"},
        "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0,
                   "width_m": 5.0, "length_m": 8.0, "doors": ["D1"]},
                  {"id": "R2", "use": "office", "area_m2": 2.0,
                   "width_m": 1.0, "length_m": 2.0}],
        "doors": [{"id": "D1", "width_m": 0.7, "connects": ["R1", "outside"],
                   "is_egress": True,
                   "extraction": {"confidence": "low",
                                  "method": "dxf_vector",
                                  "layer": "A-DOOR",
                                  "warnings": ["width read from a partially "
                                               "overlapped annotation"]}}],
    }
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(d))
    return str(p)


def _review(path, **kw):
    from src.traceable_copilot.engine_service import review_drawing
    return review_drawing(path, explainer_backend="deterministic", **kw)


def _door_findings(r):
    return [f for f in r["findings"]
            if str((f.get("element") or {}).get("id")) == "D1"
            and str(f.get("rule_id", "")).startswith("EG-")]


def test_1_low_confidence_door_width_downgrades_egress_finding(plan):
    r = _review(plan)
    fs = _door_findings(r)
    assert fs, "no egress findings on D1"
    for f in fs:
        assert f["extraction_reliability"] == "insufficient"
        c = f["confidence"]   # downgraded: string grade dropped or numeric ×0.6
        assert c == "low" or (isinstance(c, float) and c <= 0.6)
        assert f["human_reviewer_required"] is True
        assert "door:D1" in f["extraction_object_ids"]
    # behavior 7: the rule still RAN — status is the engine's, not suppressed
    assert all(f["status"] in ("pass", "warning", "fail", "info") for f in fs)


def test_2_rejected_room_extraction_invalidates_room_finding(plan):
    r0 = _review(plan)
    room_f = [f for f in r0["findings"]
              if str((f.get("element") or {}).get("id")) == "R2"
              and str(f.get("rule_id", "")).startswith(("DIM-", "ROOM-"))]
    assert room_f, "no dimension findings on undersized R2"
    r = _review(plan, extraction_confirmations={
        "room:R2": {"status": "rejected",
                    "note": "that polygon is a shaft, not a room"}})
    for f in [x for x in r["findings"]
              if str((x.get("element") or {}).get("id")) == "R2"
              and str(x.get("rule_id", "")).startswith(("DIM-", "ROOM-"))]:
        assert f["extraction_invalidated"] is True
        assert f["extraction_reliability"] == "rejected-source"
        assert f["confidence"] == "low"
        assert f["human_reviewer_required"] is True
        # engineering status untouched: the engine's verdict on the extracted
        # geometry stands; what died is its applicability
        assert f["status"] == room_f[0]["status"]


def test_3_confirmation_lifts_the_downgrade_and_modification_reruns(plan):
    r = _review(plan, extraction_confirmations={
        "door:D1": {"status": "yes", "note": "checked against the PDF"}})
    for f in _door_findings(r):
        assert f["extraction_reliability"] == "human-confirmed"
        assert f["confidence"] != "low" or f.get("assumption_ids")  # no extraction downgrade
    # modified: widening the door genuinely re-runs the egress rule
    r2 = _review(plan, extraction_confirmations={
        "door:D1": {"status": "modified", "value": {"width_m": 1.2}}})
    rec = next(x for x in r2["design"]["_extraction_ledger"]["records"]
               if x["object_id"] == "door:D1")
    assert rec["extracted_value"]["width_m"] == 1.2
    before = {f["rule_id"]: f["status"] for f in _door_findings(_review(plan))}
    after = {f["rule_id"]: f["status"] for f in _door_findings(r2)}
    assert before.get("EG-R001") == "fail"    # 0.7 m egress door fails min width
    # the human's 1.2 m value genuinely re-ran: the width failure is gone
    # (the architectural engine emits violations, not passes)
    assert after.get("EG-R001") in (None, "pass")


def test_4_extraction_confidence_appears_in_report(plan):
    from src.traceable_copilot.report import build_markdown_report
    r = _review(plan)
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "## Extraction Confidence and Human Confirmation" in md
    assert "checked by a human reviewer before professional reliance" in md
    assert "machine-extracted" in md and "human-confirmed" in md


def test_5_audit_trail_changes_after_human_confirmation(plan):
    r0 = _review(plan)
    r1 = _review(plan, extraction_confirmations={
        "door:D1": {"status": "yes", "note": "verified"}})
    v0 = r0["summary"]["extraction"]["version"]
    v1 = r1["summary"]["extraction"]["version"]
    assert v0 != v1                       # ledger content version moved
    assert r0["review_manifest"] != r1["review_manifest"]  # sealed record moved
    # and determinism holds within a confirmation state
    r0b = _review(plan)
    assert r0b["summary"]["extraction"]["version"] == v0


def test_6_dashboard_summary_counts_low_confidence(plan):
    from src.traceable_copilot.dashboard_html import _extraction_panel
    r = _review(plan)
    ex = r["summary"]["extraction"]
    assert ex["by_confidence"]["low"] >= 1
    assert "door:D1" in ex["needs_confirmation"]
    html = _extraction_panel(ex)
    assert "Extraction confidence" in html
    assert "Need confirmation" in html and "sgs-bad" in html


def test_7_register_lead_and_ga_integration(plan):
    from src.traceable_copilot.review_panel import run_panel, lead_consolidate
    r = _review(plan)
    # low-confidence extraction became a registered assumption
    assert any(e["assumption_type"] == "extracted-from-drawing"
               and e["related_element"] == "D1"
               and e["status"] == "needs_review"
               for e in r["assumption_register"]["entries"])
    # GA drawing: high-severity findings on unconfirmed extraction → Lead says so
    ga = str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf")
    rga = _review(ga)
    assert rga["summary"]["extraction"]["high_severity_on_unconfirmed"] >= 3
    lead = lead_consolidate(run_panel(rga))
    assert "unconfirmed" in lead["executive_summary"]
    assert "Extraction Review" in lead["executive_summary"]
    # contract validity of touched findings
    from src.traceable_copilot.finding_contract import validate_finding
    for f in rga["findings"]:
        assert validate_finding(f) == [], (f.get("rule_id"), validate_finding(f))
