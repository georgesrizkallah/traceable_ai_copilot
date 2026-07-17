"""Engineering Scope Matrix: coverage is declared, filtered by selection and
available inputs, surfaced in report and dashboard, and referenced by the Lead
— so a clean report can never be mistaken for full multidisciplinary approval."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _ga(**kw):
    from src.traceable_copilot.engine_service import review_drawing
    return review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                          explainer_backend="deterministic", **kw)


def _row(sm, disc):
    return next(r for r in sm["rows"] if r["discipline"] == disc)


def test_architecture_only_scope_marks_the_rest_deselected():
    from src.traceable_copilot.scope_matrix import build_scope_matrix
    design = {"rooms": [{"id": "R1"}], "doors": [{"id": "D1"}]}
    sm = build_scope_matrix(design, None,
                            selected_disciplines=["Architecture / Building Code"])
    arch = _row(sm, "Architecture / Building Code")
    assert arch["review_status"] == "included" and arch["reviewable_now"]
    steel = _row(sm, "Steel")
    assert steel["review_status"] == "excluded (deselected)"
    assert not steel["reviewable_now"]
    # deselected engine-capable disciplines appear in the limitations list
    assert any(l["discipline"] == "Steel" for l in sm["limitations"])


def test_multidisciplinary_scope_with_missing_geotech_inputs():
    """Geotechnical selected on a design without foundations: selected but not
    reviewable, with the missing input named — absence never looks like a pass."""
    from src.traceable_copilot.scope_matrix import build_scope_matrix
    design = {"rooms": [{"id": "R1"}], "members": [{"id": "B1"}]}
    sm = build_scope_matrix(design, None)  # all disciplines selected
    geo = _row(sm, "Geotechnical")
    assert geo["selected"] and not geo["reviewable_now"]
    assert "foundations" in geo["unavailable_inputs"]
    assert "selected but not reviewable" in geo["reviewable_note"]
    assert "Geotechnical" in sm["selected_but_not_reviewable"]
    assert sm["warning_banner"] and "Geotechnical" in sm["warning_banner"]


def test_transportation_selected_without_data_is_not_reviewable_not_silent():
    from src.traceable_copilot.scope_matrix import build_scope_matrix
    sm = build_scope_matrix({"rooms": [{"id": "R1"}]}, None,
                            selected_disciplines=["Transportation / Site Access"])
    t = _row(sm, "Transportation / Site Access")
    # the TRA-* screening engine exists now: the row is partial, not roadmap —
    # but with no transport data the discipline is still NOT reviewable, named
    assert t["review_status"] == "partially included"
    assert not t["reviewable_now"]
    assert "required inputs missing" in t["reviewable_note"]
    assert "Transportation / Site Access" in sm["selected_but_not_reviewable"]


def test_mep_limitations_appear_in_the_report():
    from src.traceable_copilot.report import build_markdown_report
    r = _ga()
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "### Scope limitations" in md
    assert "MEP Coordination" in md
    assert "MEP systems design and sizing are excluded" in md


def test_matrix_appears_in_report_and_dashboard():
    from src.traceable_copilot.report import build_markdown_report
    r = _ga()
    assert len(r["scope_matrix"]["rows"]) == 16
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "## Engineering Scope Matrix" in md
    assert "| Discipline | Status | Reviewable now | Owner |" in md
    # dashboard section (already exercised end-to-end by the cockpit generator)
    from src.traceable_copilot.dashboard_html import _scope_matrix_panel
    html = _scope_matrix_panel(r["scope_matrix"])
    assert "Engineering Scope Matrix" in html and html.count("scope-card") >= 16


def test_lead_reviewer_includes_scope_caveats():
    from src.traceable_copilot.review_panel import run_panel, lead_consolidate
    r = _ga()
    lead = lead_consolidate(run_panel(r))
    summary = lead["executive_summary"]
    assert "a clean result covers only the included disciplines" in summary
    assert "Transportation / Site Access" in summary
    assert lead["scope_limitations"]["selected_but_not_reviewable"]
    # deselecting a discipline is reflected through the same path
    r2 = _ga(selected_disciplines=["Architecture / Building Code",
                                   "Reinforced Concrete"])
    lead2 = lead_consolidate(run_panel(r2))
    assert "excluded/roadmap" in lead2["executive_summary"]
    assert "Steel" in lead2["executive_summary"]
