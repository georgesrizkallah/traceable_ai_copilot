"""Design Risk Twin: the graph derives every relationship from the review
bundle and invents none. Containment, edge fidelity, extraction-rejection
invalidation, code-pack blast radius, deterministic grouping, and the
boundary — a query about what the data does not contain returns empty."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.traceable_copilot import design_risk_twin as drt
from src.traceable_copilot.engine_service import review_drawing

ROOT = Path(__file__).resolve().parents[1]
GA = str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf")


def _design(tmp_path, doors_extra=None):
    d = {"project": {"name": "twin demo"},
         "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0,
                    "width_m": 5.0, "length_m": 8.0, "doors": ["D1"],
                    "extraction": {"confidence": "medium", "layer": "A-ROOM"}},
                   {"id": "R2", "use": "office", "area_m2": 4.0,
                    "width_m": 2.0, "length_m": 2.0, "doors": ["D1"],
                    "extraction": {"confidence": "low", "layer": "A-ROOM"}}],
         "doors": [{"id": "D1", "width_m": 0.7,
                    "connects": ["R1", "outside"], "is_egress": True,
                    "extraction": {"confidence": "low", "layer": "A-DOOR"},
                    **(doors_extra or {})}]}
    p = tmp_path / "twin.json"
    p.write_text(json.dumps(d))
    return str(p)


def test_graph_contains_all_findings_and_core_node_types(tmp_path):
    r = review_drawing(_design(tmp_path), explainer_backend="deterministic")
    t = drt.build_twin(r)
    assert t["counts"]["by_node_type"]["finding"] == len(r["findings"])
    for nt in ("project", "revision", "source_document", "extracted_object",
               "assumption", "code_pack", "rule", "finding", "discipline",
               "risk_category"):
        assert t["counts"]["by_node_type"].get(nt, 0) >= 1, nt
    assert "creates no engineering findings" in t["boundary"]


def test_every_finding_has_edges_to_rule_and_available_sources(tmp_path):
    r = review_drawing(_design(tmp_path), explainer_backend="deterministic")
    t = drt.build_twin(r)
    out_by = {}
    for e in t["edges"]:
        out_by.setdefault(e["from"], []).append((e["type"], e["to"]))
    for f in r["findings"]:
        fk = f"finding:{f['rule_id']}@{(f.get('element') or {}).get('id', '?')}"
        outs = out_by.get(fk, [])
        # every finding flags its rule
        assert any(et == "violates_or_flags" for et, _ in outs), fk
        # clause edge exists exactly when the data has one
        has_cite = any(et == "cites" and d.startswith("clause:")
                       for et, d in outs)
        assert has_cite == bool(f.get("clause_reference")), fk
        # extraction dependencies mirror extraction_object_ids
        dep_objs = {d for et, d in outs
                    if et == "depends_on"
                    and d.startswith("extracted_object:")}
        for oid in f.get("extraction_object_ids") or []:
            assert f"extracted_object:{oid}" in dep_objs, (fk, oid)


def test_rejected_extraction_invalidates_dependent_findings_in_graph(tmp_path):
    p = _design(tmp_path)
    r = review_drawing(p, explainer_backend="deterministic",
                       extraction_confirmations={
                           "room:R2": {"status": "rejected",
                                       "reviewer": "G",
                                       "note": "not a room — plant void"}})
    t = drt.build_twin(r)
    inval = [e for e in t["edges"] if e["type"] == "invalidated_by"
             and e["to"] == "extracted_object:room:R2"]
    assert inval, "rejection must surface as invalidated_by edges"
    # the invalidated findings genuinely depend on that object
    for e in inval:
        assert {"from": e["from"], "type": "depends_on",
                "to": "extracted_object:room:R2"} in t["edges"]
    # and blast radius from the rejected object reaches them
    br = drt.blast_radius(t, "extracted_object:room:R2")
    assert set(e["from"] for e in inval) <= set(br["findings"])


def test_changed_code_pack_produces_impacted_findings(tmp_path):
    from src.traceable_copilot import code_pack_factory as cpf
    src_a = ("Clause 10.2.1 Egress door width. The minimum clear width of "
             "egress doors shall be not less than 850 mm.")
    a = cpf.new_code_pack(jurisdiction="demo-land", authority="DA",
                          code_family="BC", edition_year="2026",
                          license_status="client_standard")
    cpf.ingest_clause_source(a, src_a)
    cpf.compile_candidates(a)
    rid = a["candidate_rules"][0]["rule_id"]
    cpf.decide_candidate(a, rid, "approve", "G. Rizkallah",
                         "verified against printed clause")
    rule = a["candidate_rules"][0]
    cpf.generate_rule_tests(rule)
    cpf.run_generated_tests(rule)
    cpf.activate_rule(a, rid)
    r = review_drawing(_design(tmp_path), explainer_backend="deterministic",
                       code_pack=a)
    t = drt.build_twin(r)
    # the amendment: 850 -> 900
    b = cpf.new_code_pack(jurisdiction="demo-land", authority="DA",
                          code_family="BC", edition_year="2027",
                          license_status="client_standard")
    cpf.ingest_clause_source(b, src_a.replace("850 mm", "900 mm"))
    cpf.compile_candidates(b)
    d = cpf.diff_code_packs(a, b, reviews=[r])
    changed = {c["clause_id"] for c in d["changed_clauses"]}
    assert "10.2.1" in changed
    # blast radius on the clause node reaches the CPK finding
    clause_node = next(n for n in t["nodes"]
                       if n.startswith("clause:") and "10.2.1" in n)
    br = drt.blast_radius(t, clause_node)
    assert any("CPK-" in f for f in br["findings"])
    assert d["re_review_queue"], "prior project must enter the re-review queue"


def test_root_cause_grouping_is_deterministic(tmp_path):
    p = _design(tmp_path)
    r1 = review_drawing(p, explainer_backend="deterministic")
    r2 = review_drawing(p, explainer_backend="deterministic")
    t1, t2 = drt.build_twin(r1), drt.build_twin(r2)
    assert t1["version"] == t2["version"]
    g1, g2 = drt.root_cause_groups(t1), drt.root_cause_groups(t2)
    assert g1 == g2 and g1, "grouping must be deterministic and non-empty"
    # ranked by count descending, ties broken by cause id
    counts = [g["count"] for g in g1]
    assert counts == sorted(counts, reverse=True)
    assert drt.critical_path(t1) == drt.critical_path(t2)
    assert len(drt.critical_path(t1, top=5)) <= 5


def test_no_query_invents_unavailable_relationships(tmp_path):
    r = review_drawing(_design(tmp_path), explainer_backend="deterministic")
    t = drt.build_twin(r)
    # blast radius of a nonexistent node: empty, flagged, never plausible
    br = drt.blast_radius(t, "clause:IMAGINARY-99.9")
    assert br["exists"] is False and br["findings"] == []
    assert "does not invent" in br["note"]
    # a missing-input query for something no finding lacks: empty
    assert drt.query(t, "findings_affected_by_missing",
                     input="unobtainium content") == []
    # unknown query names refuse rather than improvise
    with pytest.raises(ValueError, match="unknown query"):
        drt.query(t, "predict_future_failures")
    # a finding with no clause has no cites edge (spot check)
    no_clause = [f for f in r["findings"] if not f.get("clause_reference")]
    if no_clause:
        f = no_clause[0]
        fk = f"finding:{f['rule_id']}@{(f.get('element') or {}).get('id', '?')}"
        assert not any(e["from"] == fk and e["type"] == "cites"
                       and e["to"].startswith("clause:")
                       for e in t["edges"])
    # named queries return real rows on the GA review
    rga = review_drawing(GA, explainer_backend="deterministic")
    tga = drt.build_twin(rga)
    rows = drt.query(tga, "high_severity_on_unconfirmed_extraction")
    assert rows and all(str(x.get("severity", "")).lower()
                        in ("critical", "high") for x in rows)
    eg = drt.query(tga, "clauses_supporting", rule_prefix="EG-")
    assert all(x["clause"].startswith("clause:") for x in eg)
