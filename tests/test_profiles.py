"""Tests for the multi-jurisdiction code-profile overlay system."""

from __future__ import annotations

import json
from pathlib import Path

from src.traceable_copilot.profiles import apply_profile, list_profiles, load_profile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "multidiscipline" / "building_demo.json"


def test_profiles_are_listed():
    ids = {p["profile_id"] for p in list_profiles()}
    assert {"generic_demo", "ibc_based_demo", "mena_gulf_demo"} <= ids


def test_apply_profile_overrides_params_non_destructively():
    rules = json.loads((ROOT / "data" / "discipline_rules.json").read_text())
    before = next(r for r in rules["rules"] if r["id"] == "PLUMB-FIXTURE-COUNT")["params"]["occupants_per_wc"]
    prof = load_profile("ibc_based_demo")
    out = apply_profile(rules, "discipline_rules", prof)
    after = next(r for r in out["rules"] if r["id"] == "PLUMB-FIXTURE-COUNT")["params"]["occupants_per_wc"]
    # original object untouched; override applied on the copy
    assert next(r for r in rules["rules"] if r["id"] == "PLUMB-FIXTURE-COUNT")["params"]["occupants_per_wc"] == before
    assert after == 40 and after != before


def test_nested_param_merge():
    rules = json.loads((ROOT / "data" / "discipline_rules.json").read_text())
    prof = load_profile("ibc_based_demo")
    out = apply_profile(rules, "discipline_rules", prof)
    vent = next(r for r in out["rules"] if r["id"] == "MEP-VENTILATION-RATE")["params"]["rate_l_s_per_m2_by_use"]
    assert vent["office"] == 0.9


def test_profile_changes_review_outcome():
    from src.traceable_copilot.engine_service import review_drawing
    r_gen = review_drawing(str(DEMO), explainer_backend="deterministic", code_profile="generic_demo")
    r_ibc = review_drawing(str(DEMO), explainer_backend="deterministic", code_profile="ibc_based_demo")
    wc_gen = next(f for f in r_gen["findings"] if f["rule_id"] == "PLUMB-FIXTURE-COUNT")["required_value"]
    wc_ibc = next(f for f in r_ibc["findings"] if f["rule_id"] == "PLUMB-FIXTURE-COUNT")["required_value"]
    assert wc_gen != wc_ibc                       # threshold overlay actually moves the numbers
    assert r_ibc["summary"]["code_profile"]["profile_id"] == "ibc_based_demo"


def test_unknown_profile_is_safe():
    assert load_profile("does_not_exist") is None
    rules = {"rules": [{"id": "X", "params": {"a": 1}}]}
    assert apply_profile(rules, "discipline_rules", None) == rules
