"""Remediation Studio: options never violate their re-verified constraints,
unsupported families are refused, before/after values reproduce, Pareto
sorting is deterministic, conflicts are flagged, and nothing is final
without a human."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.traceable_copilot import remediation_studio as rs
from src.traceable_copilot.engine_service import review_drawing


def _review(tmp_path, name="studio"):
    d = {"project": {"name": name},
         "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0,
                    "width_m": 5.0, "length_m": 8.0, "doors": ["D1"]},
                   {"id": "R2", "use": "office", "area_m2": 4.0,
                    "width_m": 2.0, "length_m": 2.0, "doors": ["D1"]}],
         "doors": [{"id": "D1", "width_m": 0.7,
                    "connects": ["R1", "outside"], "is_egress": True}],
         "steel_members": [{"id": "SB2", "type": "beam", "section": "IPE200",
                            "grade": "S355", "L_mm": 7000,
                            "laterally_restrained": False,
                            "actions": {"Med_kNm": 120.0}}],
         "foundations": [{"id": "F1", "B_m": 1.0, "L_m": 1.0,
                          "depth_m": 1.0, "V_kN": 900,
                          "soil": {"phi_deg": 30, "c_kPa": 5,
                                   "gamma_kN_m3": 18}}]}
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps(d))
    return review_drawing(str(p), explainer_backend="deterministic")


def test_options_never_violate_deterministic_constraints(tmp_path):
    r = _review(tmp_path)
    res = rs.synthesize_options(r)
    assert res["options"], "expected options across several families"
    design = r["design"]
    from src.traceable_copilot.geotech_analysis import check_bearing
    from src.traceable_copilot.steel_analysis import run_steel_checks
    for o in res["options"]:
        assert o["constraints_satisfied"], o["option_id"]
        fixed = rs._apply(design, o["modified_design_variables"])
        if o["family"] in ("door_width", "room_dimension", "corridor_width",
                           "egress_capacity", "exit_count"):
            rule_id = o["source"]["rule_id"]
            assert rs._recheck_rule(fixed, rule_id, None), o["option_id"]
        elif o["family"] == "footing_bearing":
            fd = next(x for x in fixed["foundations"]
                      if str(x["id"]) == o["modified_design_variables"][0]
                      ["element"])
            assert float(check_bearing(fd)["utilisation"]) <= 1.0
        elif o["family"] == "steel_utilisation":
            m = next(x for x in fixed["steel_members"]
                     if str(x["id"]) == o["modified_design_variables"][0]
                     ["element"])
            utils = [(f.get("calculation") or {}).get("utilisation")
                     for f in run_steel_checks({"steel_members": [m]})]
            assert all(u is None or u <= 1.0 for u in utils), o["option_id"]


def test_option_generation_refuses_unsupported_finding_types(tmp_path):
    r = _review(tmp_path)
    # a governance (info-status) finding is refused as not-open
    unsupported = next(f for f in r["findings"]
                       if str(f["rule_id"]).startswith("DB-MISSING"))
    res = rs.synthesize_for_finding(unsupported, r["design"])
    assert res["refused"] is True
    assert "not open" in res["reason"]
    # an OPEN finding from a family with no deterministic remediation
    open_unsupported = {"rule_id": "QA-R999", "status": "fail",
                        "element": {"id": "X", "type": "process"}}
    resx = rs.synthesize_for_finding(open_unsupported, r["design"])
    assert resx["refused"] is True
    assert "refusing rather than improvising" in resx["reason"]
    # a closed finding is refused too
    closed = {"rule_id": "EG-R001", "status": "pass",
              "element": {"id": "D1", "type": "door"}}
    res2 = rs.synthesize_for_finding(closed, r["design"])
    assert res2["refused"] and "not open" in res2["reason"]
    # supported family but uncomputable constraints: honest refusal
    orphan = {"rule_id": "EG-R001", "status": "fail",
              "element": {"id": "NO-SUCH-DOOR", "type": "door"},
              "required_value": None}
    res3 = rs.synthesize_for_finding(orphan, r["design"])
    assert res3["refused"]
    assert "does not invent" in res3["reason"]


def test_before_after_values_are_reproducible(tmp_path):
    r1 = _review(tmp_path, "repro-a")
    r2 = _review(tmp_path, "repro-a2")
    a = rs.synthesize_options(r1)
    b = rs.synthesize_options(r2)
    strip = lambda res: [{k: o[k] for k in ("option_id", "before_after",
                                            "modified_design_variables",
                                            "pareto_front", "cost_proxy",
                                            "schedule_proxy", "carbon_proxy")}
                         for o in res["options"]]
    assert strip(a) == strip(b)
    assert a["version"] == b["version"]


def test_pareto_sorting_is_deterministic_and_front_consistent(tmp_path):
    r = _review(tmp_path)
    res = rs.synthesize_options(r)
    opts = res["options"]
    order1 = [o["option_id"] for o in opts]
    order2 = [o["option_id"] for o in rs.pareto_rank(list(reversed(opts)))]
    assert order1 == order2, "ranking must not depend on input order"
    fronts = [o["pareto_front"] for o in opts]
    assert fronts == sorted(fronts)
    # nothing on front 1 is dominated by anything else
    objs = {o["option_id"]: rs._objectives(o) for o in opts}
    for o in opts:
        if o["pareto_front"] == 1:
            assert not any(rs._dominates(objs[p["option_id"]],
                                         objs[o["option_id"]])
                           for p in opts if p is not o)


def test_conflicting_options_are_flagged_and_never_bundled(tmp_path):
    r = _review(tmp_path)
    res = rs.synthesize_options(r)
    # manufacture a genuine conflict: two options targeting the same door
    # width with different values (e.g. threshold fix vs capacity widening)
    base = next(o for o in res["options"] if o["family"] == "door_width")
    rival = json.loads(json.dumps(base))
    rival["option_id"] = "OPT-EG-R001-D1-99"
    rival["modified_design_variables"][0]["after"] = 1.05
    rival["affected_findings"] = ["EG-R00X@D1"]
    combined = res["options"] + [rival]
    bundles = rs.bundle_options(combined)
    assert any(set(c["options"]) == {base["option_id"], rival["option_id"]}
               for c in bundles["conflicts"])
    pkg = bundles["recommended_package"]
    assert not (base["option_id"] in pkg and rival["option_id"] in pkg), \
        "conflicting options must never share a package"
    # steel alternatives for the same member conflict too (same variable,
    # different sections) and only one enters the package
    steel = [o for o in res["options"] if o["family"] == "steel_utilisation"]
    if len(steel) >= 2:
        in_pkg = [o["option_id"] for o in steel if o["option_id"] in pkg]
        assert len(in_pkg) <= 1


def test_no_option_is_final_without_human_review(tmp_path):
    r = _review(tmp_path)
    res = rs.synthesize_options(r)
    assert all(o["status"] == "candidate" for o in res["options"])
    assert all(o["human_reviewer_required"] is True for o in res["options"])
    assert "not generative design" in res["boundary"]
    with pytest.raises(ValueError, match="named reviewer AND"):
        rs.mark_reviewer_selected(res, res["options"][0]["option_id"],
                                  "", "reason")
    with pytest.raises(ValueError, match="named reviewer AND"):
        rs.mark_reviewer_selected(res, res["options"][0]["option_id"],
                                  "G", "  ")
    sel = rs.mark_reviewer_selected(res, res["options"][0]["option_id"],
                                    "G. Rizkallah",
                                    "front-1, zero geometric disruption")
    assert sel["status"] == "reviewer_selected"       # never "final"
    assert sel["selected_by"] == "G. Rizkallah"
    assert sel["human_reviewer_required"] is True     # selection ≠ approval
    # proxies are labelled as indices, not estimates
    assert "not cost" in res["options"][0]["proxy_note"]
