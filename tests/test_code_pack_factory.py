"""Code Pack Factory: the governance chain enforced in code. Drafts never
run; approval requires a named reviewer and rationale; activation requires
generated tests that actually pass; source changes produce impact and a
re-review queue; and a demonstration pack can never be presented as official."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.traceable_copilot import code_pack_factory as cpf

ROOT = Path(__file__).resolve().parents[1]

SOURCE_A = """
Clause 10.2.1 Egress door width. The minimum clear width of egress doors
shall be not less than 850 mm measured between the face of the door and the
stop.
Clause 10.3.4 Habitable room area. Every habitable room shall have an area of
at least 6 m2.
Clause 10.4.1 General provisions. Doors shall be operable without keys.
"""

SOURCE_B = SOURCE_A.replace("not less than 850 mm", "not less than 900 mm")


def _pack(source=SOURCE_A, license_status="client_standard"):
    p = cpf.new_code_pack(jurisdiction="demo-land", authority="Demo Authority",
                          code_family="Building Code", edition_year="2026",
                          license_status=license_status, created_by="G")
    cpf.ingest_clause_source(p, source, source_name="inline")
    cpf.compile_candidates(p)
    return p


def _approved_active_rule(p):
    rid = p["candidate_rules"][0]["rule_id"]
    cpf.decide_candidate(p, rid, "approve", "G. Rizkallah",
                         "threshold matches the printed clause; quantity "
                         "mapping verified", timestamp="2026-07-11")
    rule = next(r for r in p["candidate_rules"] if r["rule_id"] == rid)
    cpf.generate_rule_tests(rule)
    res = cpf.run_generated_tests(rule)
    assert res["all_passed"], res
    return cpf.activate_rule(p, rid)


def test_threshold_extraction_is_structured_and_separate_from_prose():
    p = _pack()
    cl = {c["clause_id"]: c for c in p["clauses"]}
    th = cl["10.2.1"]["thresholds"][0]
    assert th["value"] == 850.0 and th["unit"] == "mm"
    assert th["comparator"] == ">="
    assert th["base_value"] == 0.85 and th["base_unit"] == "m"   # unit detected
    assert th["quantity_hint"] == "width_m"
    assert "shall be" in cl["10.2.1"]["prose"]      # prose preserved separately
    assert cl["10.2.1"]["anchor"]["page"] == 1      # source location preserved
    assert cl["10.2.1"]["extraction_confidence"] == "high"   # inline text
    # a clause with no numeric threshold compiles no candidate
    assert not cl["10.4.1"]["thresholds"]
    assert all(r["clause_id"] != "10.4.1" for r in p["candidate_rules"])
    # pack model integrity
    assert p["source_document_hash"] and len(p["source_document_hash"]) == 64
    assert p["candidate_rules"][0]["state"] == "draft_requires_professional_review"
    assert p["candidate_rules"][0]["active"] is False


def test_inactive_draft_rules_never_run():
    p = _pack()
    design = {"doors": [{"id": "D1", "width_m": 0.7}],
              "rooms": [{"id": "R1", "area_m2": 4.0}]}
    assert cpf.run_pack_rules(design, p) == []     # drafts: structurally silent
    # approval without tests still does not run
    rid = p["candidate_rules"][0]["rule_id"]
    cpf.decide_candidate(p, rid, "approve", "G", "verified", )
    assert cpf.run_pack_rules(design, p) == []
    # and end-to-end: a review given a drafts-only pack yields no CPK findings
    from src.traceable_copilot.engine_service import review_drawing
    import tempfile
    f = tempfile.mktemp(suffix=".json")
    Path(f).write_text(json.dumps({"project": {"name": "x"},
                                   "rooms": [{"id": "R1", "use": "office",
                                              "area_m2": 4.0, "width_m": 2.0,
                                              "length_m": 2.0}]}))
    p2 = _pack()
    r = review_drawing(f, explainer_backend="deterministic", code_pack=p2)
    assert not any(str(x["rule_id"]).startswith("CPK-") for x in r["findings"])


def test_approval_requires_reviewer_and_rationale_and_tests_gate_activation():
    p = _pack()
    rid = p["candidate_rules"][0]["rule_id"]
    with pytest.raises(ValueError, match="named reviewer AND"):
        cpf.decide_candidate(p, rid, "approve", "", "reason")
    with pytest.raises(ValueError, match="named reviewer AND"):
        cpf.decide_candidate(p, rid, "approve", "G", "   ")
    # activation before approval refuses
    with pytest.raises(ValueError, match="requires\\s+prior professional"):
        cpf.activate_rule(p, rid)
    cpf.decide_candidate(p, rid, "approve", "G. Rizkallah",
                         "verified against source")
    # activation without tests refuses
    with pytest.raises(ValueError, match="no generated tests"):
        cpf.activate_rule(p, rid)
    rule = next(r for r in p["candidate_rules"] if r["rule_id"] == rid)
    tests = cpf.generate_rule_tests(rule)
    names = {t["name"] for t in tests}
    assert {"boundary_violation", "boundary_compliant", "missing_input",
            "negative_control_far_compliant", "unit_conversion"} <= names
    res = cpf.run_generated_tests(rule)
    assert res["all_passed"]
    active = cpf.activate_rule(p, rid)
    assert active["active"] is True and active["state"] == "active"
    # history is append-only with full provenance
    h = rule["approval_history"]
    assert h[0]["reviewer"] == "G. Rizkallah" and h[0]["rationale"]
    assert h[0]["previous_status" if "previous_status" in h[0]
               else "previous_state"] == "draft_requires_professional_review"


def test_active_rule_executes_with_clause_citation_and_unit_conversion():
    p = _pack()
    _approved_active_rule(p)     # the 850 mm door-width rule
    design = {"doors": [{"id": "D1", "width_m": 0.7},
                        {"id": "D2", "width_m": 0.9}]}
    fs = cpf.run_pack_rules(design, p)
    by = {f["element"]["id"]: f for f in fs}
    assert by["D1"]["status"] == "fail" and by["D2"]["status"] == "pass"
    assert by["D1"]["clause_reference"].endswith("10.2.1")
    assert by["D1"]["calculation"]["source_hash"] == p["source_document_hash"]
    assert by["D1"]["human_reviewer_required"] is True
    assert "not licensed" in by["D1"]["explanation"]["answer"].lower() \
        or "Demonstration pack" in by["D1"]["explanation"]["answer"]
    # missing input fails closed as missing_information, never pass
    fs2 = cpf.run_pack_rules({"doors": [{"id": "D3"}]}, p)
    assert fs2[0]["status"] == "info"
    assert fs2[0]["finding_type"] == "missing_information"


def test_source_change_produces_impact_and_re_review_queue():
    a, b = _pack(SOURCE_A), _pack(SOURCE_B)
    _approved_active_rule(a)
    review = {"design": {"project": {"name": "Tower X"}},
              "findings": [{"finding_id": "F-1",
                            "clause_reference": f"{a['pack_id']} 10.2.1"}]}
    d = cpf.diff_code_packs(a, b, reviews=[review])
    changed = {c["clause_id"] for c in d["changed_clauses"]}
    assert "10.2.1" in changed
    assert any((">=", 850.0, "mm") in [tuple(t) for t in c["old_thresholds"]]
               and (">=", 900.0, "mm") in [tuple(t) for t in c["new_thresholds"]]
               for c in d["changed_clauses"] if c["clause_id"] == "10.2.1")
    assert d["affected_rules"]                         # the door-width rule
    assert d["re_review_queue"][0]["project"] == "Tower X"
    assert d["re_review_queue"][0]["findings"] == ["F-1"]
    assert d["summary"]["projects_to_re_review"] == 1


def test_demo_pack_cannot_be_presented_as_official_and_is_labelled():
    demo = _pack(license_status="demo")
    with pytest.raises(ValueError, match="cannot be presented as an "
                                         "official"):
        cpf.assert_official(demo)
    assert "DEMONSTRATION / NOT LICENSED" in cpf.pack_label(demo)
    licensed = _pack(license_status="licensed")
    cpf.assert_official(licensed)          # no raise
    assert "DEMONSTRATION" not in cpf.pack_label(licensed)
    # every review records its pack; the builtin banks are a demo pack too
    from src.traceable_copilot.engine_service import review_drawing
    from src.traceable_copilot.report import build_markdown_report
    r = review_drawing(str(ROOT / "data" / "drawings" /
                           "structural_ga_demo.dxf"),
                       explainer_backend="deterministic")
    cp = r["summary"]["code_pack"]
    assert cp["pack_id"] == "builtin-demo-clause-banks"
    assert cp["license_status"] == "demo"
    assert cp["source_document_hash"]                  # hash in the audit trail
    md = build_markdown_report(r["design"], r["findings"],
                               summary=r["summary"])
    assert "DEMONSTRATION / NOT LICENSED CODE TEXT" in md
    # an active client-standard pack executes inside a full review
    import tempfile
    p = _pack()
    _approved_active_rule(p)
    f = tempfile.mktemp(suffix=".json")
    Path(f).write_text(json.dumps({
        "project": {"name": "pack demo"},
        "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0,
                   "width_m": 5.0, "length_m": 8.0, "doors": ["D1"]}],
        "doors": [{"id": "D1", "width_m": 0.7,
                   "connects": ["R1", "outside"], "is_egress": True}]}))
    r2 = review_drawing(f, explainer_backend="deterministic", code_pack=p)
    cpk = [x for x in r2["findings"] if str(x["rule_id"]).startswith("CPK-")]
    assert cpk and cpk[0]["status"] == "fail"          # 0.7 m < 850 mm
    from src.traceable_copilot.review_panel import owner_of
    assert owner_of(cpk[0]["rule_id"]) == "building_compliance"
    from src.traceable_copilot.finding_contract import validate_finding
    assert validate_finding(cpk[0]) == [], validate_finding(cpk[0])
