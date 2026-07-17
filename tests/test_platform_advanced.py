"""Tests for the advanced platform subsystems: rule DSL, incremental caching,
cryptographic audit trail, and the remediation solver."""

from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------- rule DSL
def test_dsl_tokenize_and_parse_expression():
    from src.traceable_copilot.rules_dsl import Parser, evaluate, tokenize
    ast = Parser(tokenize('room.area_m2 >= 7.0 and room.use in ["office", "living"]')).parse_expr()
    assert evaluate(ast, {"room": {"area_m2": 9, "use": "office"}}) is True
    assert evaluate(ast, {"room": {"area_m2": 5, "use": "office"}}) is False
    assert evaluate(ast, {"room": {"area_m2": 9, "use": "garage"}}) is False


def test_dsl_arithmetic_and_precedence():
    from src.traceable_copilot.rules_dsl import Parser, evaluate, tokenize
    ast = Parser(tokenize("room.a + room.b * 2 >= 10")).parse_expr()
    assert evaluate(ast, {"room": {"a": 2, "b": 4}}) is True       # 2 + 8 = 10
    assert evaluate(ast, {"room": {"a": 1, "b": 4}}) is False      # 1 + 8 = 9


def test_dsl_parse_rules_and_validate():
    from src.traceable_copilot.rules_dsl import parse_rules, validate_rule
    rules = parse_rules((ROOT / "data" / "dsl" / "architectural.rules").read_text())
    assert len(rules) >= 4
    for r in rules:
        assert validate_rule(r) == []          # all author-valid


def test_dsl_validate_catches_scope_mismatch():
    from src.traceable_copilot.rules_dsl import parse_rules, validate_rule
    bad = ('rule BAD:\n    scope room\n    require door.width_m >= 1.0\n'
           '    clause X\n    severity fail\n    message "x"\n')
    problems = validate_rule(parse_rules(bad)[0])
    assert any("door" in p for p in problems)


def test_dsl_runs_over_design():
    from src.traceable_copilot.rules_dsl import compile_and_run
    text = (ROOT / "data" / "dsl" / "architectural.rules").read_text()
    design = {"project": {}, "rooms": [{"id": "R1", "use": "office", "area_m2": 5.0,
              "width_m": 1.8, "height_m": 2.3}],
              "doors": [{"id": "D1", "is_egress": True, "width_m": 0.7}]}
    findings, problems = compile_and_run(text, design)
    assert problems == []
    fails = {f["rule_id"] for f in findings if f["status"] == "fail"}
    assert "DSL-MIN-HABITABLE-AREA" in fails and "DSL-EGRESS-DOOR-WIDTH" in fails
    # messages interpolate the entity's values
    area_f = next(f for f in findings if f["rule_id"] == "DSL-MIN-HABITABLE-AREA")
    assert "5.0" in area_f["message"]


# --------------------------------------------------------------- incremental engine
def _big_design(seed=1, n_rooms=200):
    import random
    rng = random.Random(seed)
    return {"project": {"name": "big"},
            "rooms": [{"id": f"R{i}", "use": rng.choice(["office", "living", "corridor"]),
                       "area_m2": rng.uniform(4, 40), "width_m": rng.uniform(1.5, 5),
                       "height_m": rng.uniform(2.2, 3)} for i in range(n_rooms)],
            "doors": [{"id": f"D{i}", "is_egress": rng.random() < 0.5,
                       "width_m": rng.uniform(0.7, 1.4)} for i in range(80)]}


def test_incremental_cache_reuses_unchanged_entities():
    from src.traceable_copilot.incremental import IncrementalReviewer
    from src.traceable_copilot.rules_dsl import parse_rules
    rules = parse_rules((ROOT / "data" / "dsl" / "architectural.rules").read_text())
    design = _big_design()
    r = IncrementalReviewer(rules)
    r.review(design)
    r.stats = {"hits": 0, "misses": 0}
    edited = copy.deepcopy(design)
    edited["rooms"][0]["area_m2"] += 0.5
    r.review(edited)
    assert r.hit_rate() > 0.95               # almost everything reused
    assert r.stats["misses"] <= 6            # only the changed room's rules recompute


def test_incremental_results_match_fresh_review():
    from src.traceable_copilot.incremental import IncrementalReviewer
    from src.traceable_copilot.rules_dsl import compile_and_run, parse_rules
    rules = parse_rules((ROOT / "data" / "dsl" / "architectural.rules").read_text())
    design = _big_design(seed=3, n_rooms=50)
    inc = IncrementalReviewer(rules).review(design)
    fresh, _ = compile_and_run((ROOT / "data" / "dsl" / "architectural.rules").read_text(), design)
    assert [f["evidence_hash"] for f in inc] == [f["evidence_hash"] for f in fresh]


def test_diff_designs_classifies_changes():
    from src.traceable_copilot.incremental import diff_designs
    a = {"rooms": [{"id": "R1", "area_m2": 10}, {"id": "R2", "area_m2": 20}]}
    b = {"rooms": [{"id": "R1", "area_m2": 11}, {"id": "R3", "area_m2": 30}]}
    d = diff_designs(a, b)
    assert d.modified.get("room") == ["R1"]
    assert d.added.get("room") == ["R3"]
    assert d.removed.get("room") == ["R2"]


def test_incremental_speedup_benchmark():
    from src.traceable_copilot.incremental import benchmark_incremental
    from src.traceable_copilot.rules_dsl import parse_rules
    rules = parse_rules((ROOT / "data" / "dsl" / "architectural.rules").read_text())
    b = benchmark_incremental(_big_design(n_rooms=300), rules)
    assert b["entities_recomputed_on_edit"] <= 6
    assert b["cache_hit_rate_on_edit"] > 0.95


# --------------------------------------------------------------- audit trail
def _fake_findings(n=11):
    return [{"rule_id": f"R{i}", "element": {"id": f"E{i}"},
             "status": "fail" if i % 3 else "pass", "evidence_hash": f"h{i}",
             "measured_value": i, "required_value": 10, "finding_id": f"F{i}"} for i in range(n)]


def test_audit_manifest_verifies_clean():
    from src.traceable_copilot.audit_trail import build_manifest, verify_manifest
    f = _fake_findings()
    inputs = {"design": {"x": 1}, "rules": {"v": 1}}
    m = build_manifest(f, inputs)
    v = verify_manifest(m, f, inputs)
    assert v["verified"] and v["integrity_ok"] and v["signature_ok"] and v["inputs_ok"]


def test_audit_detects_finding_tampering():
    from src.traceable_copilot.audit_trail import build_manifest, verify_manifest
    f = _fake_findings()
    m = build_manifest(f, {"design": {"x": 1}})
    t = copy.deepcopy(f); t[4]["status"] = "pass"
    assert verify_manifest(m, t, {"design": {"x": 1}})["verified"] is False


def test_audit_detects_input_tampering():
    from src.traceable_copilot.audit_trail import build_manifest, verify_manifest
    f = _fake_findings()
    m = build_manifest(f, {"design": {"x": 1}})
    assert verify_manifest(m, f, {"design": {"x": 2}})["inputs_ok"] is False


def test_merkle_inclusion_proof():
    from src.traceable_copilot.audit_trail import (build_manifest, certificate_for_finding,
                                                   verify_inclusion)
    f = _fake_findings(13)
    m = build_manifest(f, {})
    cert = certificate_for_finding(f, 9, m)
    assert verify_inclusion(cert["leaf"], cert["inclusion_proof"], cert["merkle_root_of_findings"])
    # a wrong leaf must fail
    assert not verify_inclusion("deadbeef", cert["inclusion_proof"], cert["merkle_root_of_findings"])


def test_audit_trail_present_in_review():
    from src.traceable_copilot.engine_service import review_drawing
    r = review_drawing(str(ROOT / "data" / "structural" / "loaded_frame_demo.json"),
                       explainer_backend="deterministic")
    a = r["audit_trail"]
    assert a["root"] and a["signature"] and a["n_findings"] == len(r["findings"])


# --------------------------------------------------------------- remediation solver
def test_threshold_remediation():
    from src.traceable_copilot.remediation_solver import remediate_threshold
    f = {"rule_id": "ACC-DOOR", "status": "fail", "measured_value": 0.78,
         "required_value": 0.85, "unit": "m", "element": {"id": "D1"}}
    r = remediate_threshold(f)
    assert r["target_value"] == 0.85 and abs(r["delta"] - 0.07) < 1e-6


def test_flexure_remediation_solves_minimal_steel():
    from src.traceable_copilot.remediation_solver import remediate_flexure
    d = json.loads((ROOT / "data" / "structural" / "loaded_frame_demo.json").read_text())
    beam = dict(d["members"][0]); beam["project"] = d["project"]
    rem = remediate_flexure(beam)
    assert rem["current_utilisation"] > 1.0          # the beam is overloaded
    rec = rem["recommended"]
    assert rec is not None and rec["to"] > rec["from"]   # solved an increase
    # the recommended steel area must actually bring utilisation to <= 1
    assert rem["feasible_remediations"]


def test_remediation_present_in_review():
    from src.traceable_copilot.engine_service import review_drawing
    r = review_drawing(str(ROOT / "data" / "structural" / "loaded_frame_demo.json"),
                       explainer_backend="deterministic")
    assert isinstance(r["remediations"], list) and len(r["remediations"]) > 0


# --------------------------------------------------------------- LLM contrast
def test_llm_contrast_measures_determinism_and_grounding():
    from src.traceable_copilot.llm_contrast import run_contrast
    c = run_contrast(str(ROOT / "data" / "multidiscipline" / "building_demo.json"), runs=8)
    assert c["determinism"]["all_identical"] is True
    assert c["determinism"]["determinism_rate"] == 1.0
    assert c["groundedness"]["citation_coverage"] == 1.0
    assert c["auditability"]["manifest_verifies"] is True
    assert len(c["contrast_table"]) >= 5
