"""Design Basis of Review: declaration is enforced, never assumed. Covers the
ten behaviours the module brief requires — validation, findings, readiness,
specialist-confidence impact, report output, and audit-hash sensitivity."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _ga(basis=None):
    from src.traceable_copilot.engine_service import review_drawing
    return review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                          explainer_backend="deterministic", design_basis=basis)


def _complete():
    from src.traceable_copilot.design_basis import example_complete_basis
    return example_complete_basis()


def test_valid_complete_basis_yields_no_db_findings_and_full_readiness():
    r = _ga(_complete())
    assert not [f for f in r["findings"] if f["rule_id"].startswith("DB-")]
    db = r["summary"]["design_basis"]
    assert db["basis_declared"] is True and db["missing_critical"] == []
    assert db["readiness_score"] > 50  # optional items may still be undeclared


def test_missing_jurisdiction_is_a_finding_not_an_assumption():
    b = _complete(); b["jurisdiction"] = None
    r = _ga(b)
    f = next(x for x in r["findings"] if x["rule_id"] == "DB-MISSING-JURISDICTION")
    assert f["status"] == "info"  # a validity limit, not a code violation
    assert f["finding_type"] == "not_reviewed_missing_design_basis"
    assert f["human_reviewer_required"] is True
    assert "never silently assumes" in " ".join(f["assumptions"])


def test_missing_code_year_and_occupancy_are_flagged():
    b = _complete(); b["building_code_year"] = ""; b["occupancy_classification"] = None
    rules = {f["rule_id"] for f in _ga(b)["findings"]}
    assert "DB-MISSING-BUILDING-CODE-YEAR" in rules
    assert "DB-MISSING-OCCUPANCY-CLASSIFICATION" in rules


def test_structural_and_geotech_basis_required_only_when_entities_present():
    """Conditional criticality: the GA drawing has members, steel and
    foundations, so structural_system and geotechnical_report_available are
    required; a bare architectural design does not require them."""
    from src.traceable_copilot.design_basis import required_fields
    b = _complete(); b["structural_system"] = None
    b["geotechnical_report_available"] = None
    rules = {f["rule_id"] for f in _ga(b)["findings"]}
    assert "DB-MISSING-STRUCTURAL-SYSTEM" in rules
    assert "DB-MISSING-GEOTECHNICAL-REPORT-AVAILABLE" in rules
    bare = {"rooms": [{"id": "R1"}]}
    req = required_fields(bare)
    assert "structural_system" not in req
    assert "geotechnical_report_available" not in req


def test_false_is_a_declared_answer_not_a_missing_one():
    b = _complete()
    assert b["geotechnical_report_available"] is False
    rules = {f["rule_id"] for f in _ga(b)["findings"]}
    assert "DB-MISSING-GEOTECHNICAL-REPORT-AVAILABLE" not in rules


def test_readiness_score_drops_with_missing_critical_items():
    from src.traceable_copilot.design_basis import validate_basis
    design = {"members": [1], "steel_members": [1], "foundations": [1]}
    full = validate_basis(_complete(), design)["readiness_score"]
    b = _complete(); b["jurisdiction"] = None; b["building_code_year"] = None
    partial = validate_basis(b, design)["readiness_score"]
    assert partial <= full - 24  # 12 points per missing critical item
    empty = validate_basis({}, design)["readiness_score"]
    assert empty == 0


def test_specialist_confidence_is_dampened_by_missing_basis():
    from src.traceable_copilot.review_panel import run_panel
    r_full, r_none = _ga(_complete()), _ga({})
    order = {"low": 0, "medium": 1, "high": 2, "n/a": 99}
    for key in ("geotechnical", "steel", "structural_analysis", "concrete"):
        c_full = run_panel(r_full)["specialist_reports"][key]["confidence"]
        c_none = run_panel(r_none)["specialist_reports"][key]["confidence"]
        assert order[c_none] <= order[c_full], key
    # at least one specialist must actually drop (the GA ingestion grade allows it)
    assert any(
        order[run_panel(r_none)["specialist_reports"][k]["confidence"]]
        < order[run_panel(r_full)["specialist_reports"][k]["confidence"]]
        for k in ("geotechnical", "steel", "structural_analysis", "concrete"))


def test_report_includes_the_design_basis_section():
    from src.traceable_copilot.report import build_markdown_report
    r = _ga(_complete())
    md = build_markdown_report(r["design"], r["findings"], summary=r["summary"])
    assert "## Design Basis of Review" in md
    assert "Review readiness score" in md
    assert "confirmed by a qualified professional" in md
    b = dict(_complete()); b["jurisdiction"] = None
    r2 = _ga(b)
    md2 = build_markdown_report(r2["design"], r2["findings"], summary=r2["summary"])
    assert "Undeclared required items" in md2 and "jurisdiction" in md2


def test_basis_hash_changes_when_basis_changes_and_is_in_the_summary():
    from src.traceable_copilot.design_basis import basis_hash
    b1 = _complete(); b2 = _complete(); b2["building_code_year"] = "2027-demo"
    assert basis_hash(b1) != basis_hash(b2)
    r = _ga(b1)
    assert r["summary"]["design_basis"]["basis_sha256"] == basis_hash(b1)


def test_db_findings_satisfy_the_contract_and_are_owned_by_qa_qc():
    from src.traceable_copilot.finding_contract import validate_finding
    from src.traceable_copilot.review_panel import owner_of, run_panel
    r = _ga({})
    dbs = [f for f in r["findings"] if f["rule_id"].startswith("DB-")]
    assert dbs
    for f in dbs:
        assert validate_finding(f) == [], (f["rule_id"], validate_finding(f))
        assert owner_of(f["rule_id"]) == "qa_qc"
    rep = run_panel(r)["specialist_reports"]["qa_qc"]
    assert any(f["rule_id"].startswith("DB-") for f in rep["findings"])
