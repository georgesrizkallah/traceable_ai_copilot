"""The multi-specialist review panel: ownership exclusivity/totality, the shared
reporting format, honest gap declaration, and the Lead's synthesis-only invariant."""
from __future__ import annotations

import inspect
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_SHARED_KEYS = {"specialist", "scope_reviewed", "checklist", "inputs_required",
                "failure_modes_detected", "information_available",
                "information_missing", "findings", "questions_for_other_reviewers",
                "assumptions", "confidence", "counts"}


def _ga_review():
    from src.traceable_copilot.engine_service import review_drawing
    return review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                          explainer_backend="deterministic")


def test_ownership_is_exclusive_and_total():
    """Every finding the platform can emit is owned by exactly one specialist —
    overlap prevention by construction, and totality via the QA/QC catch-all."""
    from src.traceable_copilot.review_panel import owner_of, run_panel
    from src.traceable_copilot.engine_service import review_drawing
    seen: dict[str, str] = {}
    for path in ("data/drawings/structural_ga_demo.dxf",
                 "data/structural/loaded_frame_demo.json",
                 "data/multidiscipline/building_demo.json"):
        r = review_drawing(str(ROOT / path), explainer_backend="deterministic")
        panel = run_panel(r)
        owned_total = sum(sum(rep["counts"].values())
                          for rep in panel["specialist_reports"].values())
        assert owned_total == len(r["findings"]), f"panel not total on {path}"
        for f in r["findings"]:
            rid = str(f.get("rule_id"))
            owner = owner_of(rid)
            assert seen.setdefault(rid, owner) == owner  # stable, single owner


def test_every_specialist_emits_the_shared_format():
    from src.traceable_copilot.review_panel import run_panel
    panel = run_panel(_ga_review())
    assert len(panel["specialist_reports"]) == 10
    for rep in panel["specialist_reports"].values():
        assert _SHARED_KEYS <= set(rep.keys()), f"{rep.get('specialist')} incomplete"
        assert rep["confidence"] in ("high", "medium", "low", "n/a")


def test_specialists_route_findings_to_the_right_discipline():
    from src.traceable_copilot.review_panel import run_panel
    panel = run_panel(_ga_review())
    reps = panel["specialist_reports"]
    geo_rules = {f["rule_id"] for f in reps["geotechnical"]["findings"]}
    assert geo_rules and all(r.startswith("GEO-") for r in geo_rules)
    conc_rules = {f["rule_id"] for f in reps["concrete"]["findings"]}
    assert "ST-FLEXURE-ULS" in conc_rules and "ST-SHEAR-ULS" in conc_rules
    build_rules = {f["rule_id"] for f in reps["constructability"]["findings"]}
    assert build_rules <= {"ST-BAR-SPACING-MIN", "ST-LAYERS-FIT"} and build_rules
    serv_rules = {f["rule_id"] for f in reps["serviceability"]["findings"]}
    assert "ST-DEFLECTION-SD" in serv_rules or "ST-SPAN-DEPTH" in serv_rules


def test_steel_reviewer_is_real_and_keeps_the_ltb_honesty_boundary():
    from src.traceable_copilot.review_panel import run_panel
    r = _ga_review()
    rep = run_panel(r)["specialist_reports"]["steel"]
    rules = {f["rule_id"] for f in rep["findings"]}
    assert "STL-BENDING-ULS" in rules and "STL-COMPRESSION-BUCKLING" in rules
    assert "STL-BOLT-SHEAR" in rules and "STL-WELD-RESISTANCE" in rules
    # the unrestrained beam with a stated length is now VERIFIED, not flagged:
    # LTB is computed (STL-LTB) and no restraint gap is reported for it
    assert "STL-LTB" in rules
    assert not any("SB2" in m["item"] for m in rep["information_missing"])
    # the honesty boundary remains for a beam with NEITHER restraint NOR length:
    # Mcr cannot be computed, so the gap is reported High, never silently passed
    for m in r["design"]["steel_members"]:
        if m["id"] == "SB2":
            m.pop("L_mm", None); m.pop("Lcr_mm", None)
    rep2 = run_panel(r)["specialist_reports"]["steel"]
    assert any("SB2" in m["item"] and "unbraced length" in m["item"]
               and m["severity"] == "High" for m in rep2["information_missing"])
    assert "DECLARED GAP" not in rep["scope_reviewed"]


def test_missing_information_is_first_class():
    """Stripping soil stiffness must surface as missing info (settlement not
    verifiable), never as a silent pass."""
    from src.traceable_copilot.review_panel import run_panel
    r = _ga_review()
    for f in r["design"].get("foundations", []):
        f.get("soil", {}).pop("E_mpa", None)
    # re-panel on the modified design (findings unchanged; probes see the design)
    rep = run_panel(r)["specialist_reports"]["geotechnical"]
    assert any("soil stiffness" in m["item"] for m in rep["information_missing"])


def test_lead_synthesises_and_never_re_reviews():
    from src.traceable_copilot.review_panel import run_panel, lead_consolidate
    # signature-level: the Lead can only see the panel
    params = list(inspect.signature(lead_consolidate).parameters)
    assert params == ["panel"]
    review = _ga_review()
    panel = run_panel(review)
    lead = lead_consolidate(panel)
    # every risk-register entry traces to a specialist finding; no new checks
    specialist_rules = {(f["rule_id"], (f.get("element") or {}).get("id"))
                        for rep in panel["specialist_reports"].values()
                        for f in rep["findings"]}
    for row in lead["risk_register"]:
        assert (row["rule"], row["element"]) in specialist_rules
    # ranked: High before Medium
    sev = [row["severity"] for row in lead["risk_register"]]
    assert sev == sorted(sev, key=lambda s: {"High": 0, "Medium": 1}.get(s, 9))
    # the GA demo genuinely triggers both engineered interactions
    names = {i["name"] for i in lead["interactions"]}
    assert "settlement-serviceability" in names
    assert "bearing-superstructure" in names
    assert lead["executive_summary"] and lead["counts"]["specialists"] == 10


def test_panel_and_lead_are_bit_for_bit_deterministic():
    """The panel inherits the platform's core guarantee: identical input, identical
    output — including across the parallel specialist execution."""
    import json
    from src.traceable_copilot.review_panel import run_panel_review
    review = _ga_review()
    a = json.dumps(run_panel_review(review), sort_keys=True, default=str)
    b = json.dumps(run_panel_review(review), sort_keys=True, default=str)
    assert a == b
