"""Revision Comparison and Finding Delta: what changed between two reviews —
with the professional refusal at its core: a finding that disappeared because
its inputs disappeared was not resolved."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BASE = {
    "project": {"name": "revision demo"},
    "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0,
               "width_m": 5.0, "length_m": 8.0, "doors": ["D1"]},
              {"id": "R2", "use": "office", "area_m2": 2.0,
               "width_m": 1.0, "length_m": 2.0}],
    "doors": [{"id": "D1", "width_m": 0.7, "connects": ["R1", "outside"],
               "is_egress": True}],
}


def _review(design, tmp_path, name, **kw):
    from src.traceable_copilot.engine_service import review_drawing
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps(design))
    return review_drawing(str(p), explainer_backend="deterministic", **kw)


def _delta(prev, curr):
    from src.traceable_copilot.revision_delta import compute_revision_delta
    return compute_revision_delta(prev, curr)


def _keyed(items, rule, elem):
    return [x for x in items
            if x.get("rule_id") == rule
            and str(x.get("element") or x.get("element_id")) == str(elem)]


def test_1_finding_persists_unchanged(tmp_path):
    r0 = _review(BASE, tmp_path, "a")
    r1 = _review(BASE, tmp_path, "b")
    d = _delta(r0, r1)
    assert d["delta_summary"]["introduced"] == 0
    assert d["delta_summary"]["resolved_by_design_change"] == 0
    assert d["delta_summary"]["field_changes"] == 0
    assert "EG-R001@D1" in [k.replace("door@", "").replace("@door", "")
                            or k for k in []] or d["delta_summary"]["unchanged"] > 0
    assert any("EG-R001" in k for k in d["unchanged"])


def test_2_finding_resolved_by_design_change(tmp_path):
    import copy
    r0 = _review(BASE, tmp_path, "a")
    fixed = copy.deepcopy(BASE)
    fixed["doors"][0]["width_m"] = 1.2          # the design fixed the door
    r1 = _review(fixed, tmp_path, "b")
    d = _delta(r0, r1)
    hit = _keyed(d["disappeared_classified"], "EG-R001", "D1")
    assert hit and hit[0]["classification"] == "resolved_by_design_change"
    assert "violation no longer occurs" in hit[0]["note"]
    # the professional refusal: remove the undersized ROOM instead — its
    # dimension finding disappears, but that is NOT resolution
    gone = copy.deepcopy(BASE)
    gone["rooms"] = [r for r in gone["rooms"] if r["id"] != "R2"]
    r2 = _review(gone, tmp_path, "c")
    d2 = _delta(r0, r2)
    r2_hits = [x for x in d2["disappeared_classified"]
               if x["element"] == "R2" and x["previous_status"]
               in ("fail", "warning")]
    assert r2_hits
    assert all(x["classification"] == "not_verifiable_missing_current_data"
               for x in r2_hits)
    assert "absence of a finding is not resolution" in r2_hits[0]["note"]


def test_3_new_finding_introduced(tmp_path):
    import copy
    r0 = _review(BASE, tmp_path, "a")
    worse = copy.deepcopy(BASE)
    worse["doors"].append({"id": "D2", "width_m": 0.6,
                           "connects": ["R2", "R1"], "is_egress": True})
    r1 = _review(worse, tmp_path, "b")
    d = _delta(r0, r1)
    assert d["delta_summary"]["introduced"] >= 1
    assert any("D2" in str(i) for i in d["introduced"])


def test_4_severity_change_is_a_field_change_not_a_new_finding(tmp_path):
    """Identity survives severity movement: shrinking R2 further moves its
    dimension findings' computed quantities/severity without breaking the
    match — the brief's reason for keying on rule+element, not finding type."""
    import copy
    r0 = _review(BASE, tmp_path, "a")
    worse = copy.deepcopy(BASE)
    worse["rooms"][1]["area_m2"] = 1.0
    worse["rooms"][1]["width_m"] = 0.8
    r1 = _review(worse, tmp_path, "b")
    d = _delta(r0, r1)
    changed = [c for c in d["field_changes"] if c["element"] == "R2"]
    assert changed, d["delta_summary"]
    assert any("computed_quantity" in c["changes"] or "severity" in c["changes"]
               for c in changed)
    # and none of R2's persisting rules were misread as introduced/resolved
    assert not _keyed(d["introduced"], changed[0]["rule_id"], "R2")


def test_5_confidence_changes_because_extraction_confirmed(tmp_path):
    import copy
    lowconf = copy.deepcopy(BASE)
    lowconf["doors"][0]["extraction"] = {"confidence": "low",
                                         "method": "dxf_vector"}
    r0 = _review(lowconf, tmp_path, "a")
    r1 = _review(lowconf, tmp_path, "b",
                 extraction_confirmations={"door:D1": {"status": "yes"}})
    d = _delta(r0, r1)
    hits = [c for c in d["field_changes"]
            if "extraction_confidence" in c["changes"]
            or "confidence" in c["changes"]]
    assert hits
    assert any(c["changes"].get("extraction_confidence", {}).get("to")
               == "human-confirmed" for c in hits)


def test_6_reviewer_status_change_is_tracked(tmp_path):
    from src.traceable_copilot.reviewer_workflow import (make_decision,
                                                         workflow_key)
    r0 = _review(BASE, tmp_path, "a")
    eg = next(f for f in r0["findings"] if f["rule_id"] == "EG-R001")
    dec = {}
    make_decision(dec, workflow_key(eg), "accepted", "G. Rizkallah",
                  comment="confirmed on plan", timestamp="2026-07-08")
    r1 = _review(BASE, tmp_path, "b", review_decisions=dec)
    d = _delta(r0, r1)
    hits = [c for c in d["field_changes"]
            if c["changes"].get("human_review_status", {}).get("to")
            == "accepted"]
    assert hits and hits[0]["rule_id"] == "EG-R001"


def test_7_identity_survives_explanation_text_change(tmp_path):
    """finding_key reads rule + element only — regenerated prose cannot break
    the match. Proven structurally and end-to-end."""
    from src.traceable_copilot.review_diff import finding_key
    import copy
    r0 = _review(BASE, tmp_path, "a")
    f = copy.deepcopy(next(x for x in r0["findings"]
                           if x["rule_id"] == "EG-R001"))
    k0 = finding_key(f)
    f["explanation"] = {"answer": "completely different generated prose"}
    assert finding_key(f) == k0
    r1 = _review(BASE, tmp_path, "b")
    for x in r1["findings"]:
        if x["rule_id"] == "EG-R001":
            x["explanation"] = {"answer": "rewritten"}
    d = _delta(r0, r1)
    assert not _keyed(d["introduced"], "EG-R001", "D1")
    assert not _keyed(d["disappeared_classified"], "EG-R001", "D1")


def test_8_diff_appears_in_report_and_lead(tmp_path):
    import copy
    from src.traceable_copilot.revision_delta import attach_revision_delta
    from src.traceable_copilot.report import build_markdown_report
    from src.traceable_copilot.review_panel import run_panel, lead_consolidate
    r0 = _review(BASE, tmp_path, "a")
    fixed = copy.deepcopy(BASE)
    fixed["doors"][0]["width_m"] = 1.2
    fixed["rooms"] = [r for r in fixed["rooms"] if r["id"] != "R2"]
    r1 = _review(fixed, tmp_path, "b")
    attach_revision_delta(r1, r0)
    md = build_markdown_report(r1["design"], r1["findings"],
                               summary=r1["summary"])
    assert "## Revision Delta" in md
    assert "Executive summary of changes" in md
    assert "Resolved critical/high issues" in md
    assert "Design information still missing" in md
    assert "absence of a finding is not resolution" in md
    lead = lead_consolidate(run_panel(r1))
    assert "Revision delta:" in lead["executive_summary"]
    assert "absence is not resolution" in lead["executive_summary"]
