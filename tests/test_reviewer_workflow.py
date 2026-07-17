"""Human Reviewer Workflow: findings are preliminary until a human decides.
Enforcement is at decision time (reject needs a reason, resolve needs a note,
requires-information needs real links), history is append-only, and every
decision moves the sealed manifest."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from src.traceable_copilot.reviewer_workflow import (
    BOUNDARY_STATEMENT, apply_review_decisions, load_decisions, make_decision,
    save_decisions, workflow_key, workflow_rollup)

ROOT = Path(__file__).resolve().parents[1]
GA = str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf")


def _review(**kw):
    from src.traceable_copilot.engine_service import review_drawing
    return review_drawing(GA, explainer_backend="deterministic", **kw)


def _ltb_key(r):
    return workflow_key(next(f for f in r["findings"]
                             if f["rule_id"] == "STL-LTB"))


def test_1_new_findings_start_open():
    r = _review()
    assert r["findings"]
    assert all(f["current_review_status"] == "open" for f in r["findings"])
    assert all(f["original_status"] == f["status"] for f in r["findings"])
    assert r["summary"]["review_workflow"]["accepted"] == 0
    assert r["summary"]["review_workflow"]["boundary_statement"] == BOUNDARY_STATEMENT


def test_2_accept_finding():
    r0 = _review()
    dec = {}
    make_decision(dec, _ltb_key(r0), "accepted", "G. Rizkallah",
                  comment="verified against the hand derivation",
                  timestamp="2026-07-06T10:00")
    r = _review(review_decisions=dec)
    ltb = next(f for f in r["findings"] if f["rule_id"] == "STL-LTB")
    assert ltb["current_review_status"] == "accepted"
    assert ltb["original_status"] == "fail"        # machine verdict untouched
    assert ltb["reviewer_comment"].startswith("verified")
    assert r["summary"]["review_workflow"]["accepted"] == 1


def test_3_reject_requires_reason():
    dec = {}
    with pytest.raises(ValueError, match="requires a reason"):
        make_decision(dec, "X@Y", "rejected_false_positive", "G. Rizkallah")
    make_decision(dec, "X@Y", "rejected_false_positive", "G. Rizkallah",
                  reason="element is demolished in this revision")
    assert dec["X@Y"]["reviewer_decision_reason"]


def test_4_resolve_requires_note():
    dec = {}
    with pytest.raises(ValueError, match="resolution note"):
        make_decision(dec, "X@Y", "resolved", "G. Rizkallah")
    make_decision(dec, "X@Y", "resolved", "G. Rizkallah",
                  resolution_note="section upsized to IPE360; re-review clean")
    assert dec["X@Y"]["resolution_note"]


def test_5_requires_information_links_to_real_gaps():
    dec = {}
    with pytest.raises(ValueError, match="must link"):
        make_decision(dec, "X@Y", "requires_information", "G. Rizkallah")
    r0 = _review()
    geo = next(f for f in r0["findings"] if f["rule_id"] == "GEO-REPORT-MISSING")
    key = workflow_key(geo)
    # a link that matches nothing on the finding is a validation problem
    make_decision(dec, key, "requires_information", "G. Rizkallah",
                  linked_items=["something unrelated"])
    r_bad = _review(review_decisions=dec)
    assert any("match no missing input" in p for p in
               r_bad["summary"]["review_workflow"]["validation_problems"])
    # linking to the finding's actual gap is clean
    dec2 = {}
    make_decision(dec2, key, "requires_information", "G. Rizkallah",
                  linked_items=list(geo["required_inputs"])[:1])
    r_ok = _review(review_decisions=dec2)
    assert "validation_problems" not in r_ok["summary"]["review_workflow"]


def test_6_decision_history_is_append_only():
    dec = {}
    make_decision(dec, "X@Y", "assigned", "A", assigned_to="steel team",
                  timestamp="t1")
    first = copy.deepcopy(dec["X@Y"]["decision_history"][0])
    make_decision(dec, "X@Y", "in_progress", "B", timestamp="t2")
    make_decision(dec, "X@Y", "resolved", "B", resolution_note="done",
                  timestamp="t3")
    h = dec["X@Y"]["decision_history"]
    assert len(h) == 3
    assert h[0] == first                      # prior entries untouched
    assert [x["previous_status"] for x in h] == ["open", "assigned",
                                                 "in_progress"]
    assert [x["new_status"] for x in h] == ["assigned", "in_progress",
                                            "resolved"]


def test_7_report_shows_both_statuses():
    from src.traceable_copilot.report import build_markdown_report
    r0 = _review()
    dec = {}
    make_decision(dec, _ltb_key(r0), "accepted", "G. Rizkallah",
                  comment="governs; upsizing", timestamp="2026-07-06")
    geo = next(f for f in r0["findings"] if f["rule_id"] == "GEO-REPORT-MISSING")
    make_decision(dec, workflow_key(geo), "requires_information",
                  "G. Rizkallah", linked_items=list(geo["required_inputs"])[:1])
    r = _review(review_decisions=dec)
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "## Review Action Register" in md
    assert BOUNDARY_STATEMENT in md
    for section in ("### Open Findings", "### Accepted Findings",
                    "### Required Information Items",
                    "### Reviewer Decision Log"):
        assert section in md, section
    assert "machine: fail" in md              # both statuses side by side


def test_8_dashboard_status_counts():
    from src.traceable_copilot.dashboard_html import _workflow_panel
    r0 = _review()
    dec = {}
    make_decision(dec, _ltb_key(r0), "accepted", "G")
    r = _review(review_decisions=dec)
    wf = r["summary"]["review_workflow"]
    assert wf["counts"]["accepted"] == 1
    assert wf["counts"]["open"] == wf["generated"] - 1
    html = _workflow_panel(wf)
    assert "Reviewer workflow" in html and "Open high-severity" in html
    assert BOUNDARY_STATEMENT.split(".")[0] in html


def test_9_audit_hash_changes_after_reviewer_decision():
    def content(r):
        # the manifest envelope carries generated_at_utc (operational sealing
        # time); the replayable CONTENT is everything else
        return {k: v for k, v in r["review_manifest"].items()
                if k != "generated_at_utc"}
    r0 = _review()
    dec = {}
    make_decision(dec, _ltb_key(r0), "accepted", "G. Rizkallah",
                  timestamp="2026-07-06T10:00")
    r1 = _review(review_decisions=dec)
    assert content(r0) != content(r1)         # the decision moved the record
    # and determinism within a decision state holds for the content
    r1b = _review(review_decisions=dec)
    assert content(r1) == content(r1b)


def test_10_lead_separates_generated_from_accepted_and_persistence(tmp_path):
    from src.traceable_copilot.review_panel import run_panel, lead_consolidate
    r0 = _review()
    dec = {}
    make_decision(dec, _ltb_key(r0), "accepted", "G. Rizkallah")
    p = save_decisions(tmp_path / "decisions.json", dec)
    r = _review(review_decisions=load_decisions(p))   # JSON round-trip
    lead = lead_consolidate(run_panel(r))
    s = lead["executive_summary"]
    assert "generated" in s and "human-accepted" in s
    assert "No finding is final until a human reviewer accepts" in s
    assert "OPEN awaiting reviewer decision" in s
