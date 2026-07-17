"""Engineering Assumption Register: no hidden defaults, deterministic identity,
surgical linking, one-directional confidence effects, and full surfacing in
report and dashboard."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _ga(**kw):
    from src.traceable_copilot.engine_service import review_drawing
    return review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                          explainer_backend="deterministic", **kw)


def test_registering_covers_all_declared_sources_with_no_hidden_defaults():
    """Every demonstration factor the engines rely on must be an entry: the LTB
    C1 assumption, drained soil, the uniform-stratum default, groundwater gap,
    per-beam restraint statements, room-use extraction."""
    r = _ga()
    texts = " | ".join(e["assumption_text"] for e in r["assumption_register"]["entries"])
    for needle in ("C1 = 1.0", "drained soil parameters",
                   "uniform bearing stratum", "groundwater not considered",
                   "laterally restrained", "unbraced length taken from the drawing",
                   "room use"):
        assert needle in texts, needle
    # deterministic identity: two runs, same register
    r2 = _ga()
    assert r["assumption_register"] == r2["assumption_register"]


def test_no_duplicate_assumptions():
    from src.traceable_copilot.assumption_register import (
        build_assumption_register, register_assumption)
    r = _ga()
    es = r["assumption_register"]["entries"]
    keys = [(e["discipline"], e["related_element"], e["assumption_text"]) for e in es]
    assert len(keys) == len(set(keys))
    reg = build_assumption_register(r["design"], r["findings"])
    n = len(reg["entries"])
    dup = register_assumption(reg, discipline="steel", related="SB1",
                              text="beam declared fully laterally restrained "
                                   "(LTB check not required)",
                              a_type="extracted-from-drawing",
                              source="drawing restraint callout",
                              source_conf="high", impact="x", checks=["STL-"],
                              severity="high")
    assert len(reg["entries"]) == n and dup["assumption_id"]  # returned, not re-added


def test_findings_link_to_relevant_assumptions_only():
    r = _ga()
    reg = r["assumption_register"]
    ltb = next(f for f in r["findings"] if f["rule_id"] == "STL-LTB")
    linked = {e["assumption_id"]: e for e in reg["entries"]
              if e["assumption_id"] in ltb["assumption_ids"]}
    assert any("C1 = 1.0" in e["assumption_text"] for e in linked.values())
    assert any(e["related_element"] == "SB2" for e in linked.values())
    # element-scoped entries of OTHER members never link
    assert not any(e["related_element"] == "SB1" for e in linked.values())
    # back-links recorded
    sb2 = next(e for e in reg["entries"] if e["related_element"] == "SB2")
    assert ltb["finding_id"] in sb2["affected_findings"]
    # project-wide entries (no concrete rule family) stay at register level
    wide = [e for e in reg["entries"] if not [p for p in e["affected_checks"] if p]]
    assert wide and all(not e["affected_findings"] for e in wide)


def test_confidence_downgrade_is_one_directional():
    """Unconfirmed needs_review assumptions downgrade linked findings; a full
    basis plus confirmations removes the downgrade but never lifts confidence
    above the ingestion grade — no false certainty."""
    from src.traceable_copilot.design_basis import example_complete_basis
    r_bare = _ga()
    geo_bare = next(f for f in r_bare["findings"] if f["rule_id"] == "GEO-BEARING")
    assert geo_bare["confidence"] == "low"  # groundwater gap is needs_review
    reg = r_bare["assumption_register"]
    gw = next(e for e in reg["entries"]
              if "groundwater not considered" in e["assumption_text"])
    r_conf = _ga(design_basis=example_complete_basis(),
                 assumption_overrides={gw["assumption_id"]:
                                       {"human_confirmed": True,
                                        "status": "confirmed"}})
    geo_conf = next(f for f in r_conf["findings"] if f["rule_id"] == "GEO-BEARING")
    ing = (r_conf["design"]["ingestion"] or {}).get("confidence", "medium")
    order = {"low": 0, "medium": 1, "high": 2}
    assert order[geo_conf["confidence"]] > order[geo_bare["confidence"]]
    assert order[geo_conf["confidence"]] <= order.get(str(ing), 1)


def test_rejected_assumption_invalidates_linked_findings_without_touching_status():
    r0 = _ga()
    reg = r0["assumption_register"]
    sb1 = next(e for e in reg["entries"] if e["related_element"] == "SB1")
    r = _ga(assumption_overrides={sb1["assumption_id"]: {"status": "rejected"}})
    bend = next(f for f in r["findings"]
                if f["rule_id"] == "STL-BENDING-ULS"
                and f["element"]["id"] == "SB1")
    assert bend["confidence"] == "low"
    assert bend["human_reviewer_required"] is True
    assert bend.get("assumption_invalidated") is True
    assert bend["status"] == "pass"  # engineering status untouched: SB1 still
    # passes plain bending; what died is the certainty that plain bending governs


def test_report_includes_the_register():
    from src.traceable_copilot.report import build_markdown_report
    r = _ga()
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "## Engineering Assumption Register" in md
    assert "| ID | Discipline | Assumption |" in md
    assert "C1 = 1.0" in md and "high-risk unconfirmed" in md


def test_high_risk_assumptions_appear_in_dashboard():
    from src.traceable_copilot.dashboard_html import _assumption_panel
    r = _ga()
    html = _assumption_panel(r["assumption_register"])
    assert "High-risk assumptions" in html
    assert "asm-row" in html and "If wrong:" in html
    roll = r["summary"]["assumption_register"]
    assert roll["high_risk_unconfirmed"] and roll["unresolved"] > 0
