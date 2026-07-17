"""Adversarial / property-based hardening tests.

These do not check specific compliance answers; they check *invariants* that must
hold for any input — the properties a technical reviewer would try to break:

* no engine crashes on malformed, extreme, contradictory or missing data;
* feature extractors never emit NaN/inf (which would poison the ML layer);
* the review is deterministic — identical input yields identical findings and
  evidence hashes (the core auditability guarantee);
* checks are applicability-gated — absent inputs produce no spurious findings.

Randomised cases use a fixed seed so failures are reproducible.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

from src.traceable_copilot.coordination_checks import run_coordination_checks
from src.traceable_copilot.engineering_checks import run_engineering_checks
from src.traceable_copilot.multidiscipline_checks import run_multidiscipline_checks

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def packs():
    return {
        "dr": json.loads((ROOT / "data" / "discipline_rules.json").read_text()),
        "dc": json.loads((ROOT / "data" / "discipline_clause_bank.json").read_text()),
        "sr": json.loads((ROOT / "data" / "struct_rules.json").read_text()),
        "sc": json.loads((ROOT / "data" / "struct_clause_bank.json").read_text()),
    }


_MALFORMED = [
    {},
    {"rooms": []},
    {"rooms": [{"id": "R", "use": "office", "area_m2": None, "width_m": None}]},
    {"rooms": [{"id": "R", "use": "corridor", "area_m2": -50, "width_m": -2}]},
    {"rooms": [{"id": "R", "use": "office", "area_m2": "big", "width_m": "wide"}]},
    {"rooms": [{"id": "R", "use": "assembly", "area_m2": 1e12, "occupants": 1e9}]},
    {"rooms": [{"area_m2": 50}]},                       # missing id/use
    {"members": [{"id": "M", "type": "wall", "thickness_mm": 200, "reinforcement": None}]},
    {"members": [{"id": "M", "type": "slab", "thickness_mm": 0, "span_mm": 0}]},
    {"members": [{}]},                                  # empty member
    {"systems": {"panel_kva": 0, "equipment": [{"load_kw": None}]}},
    {"doors": [{"id": "D", "width_m": None, "is_egress": True, "on_accessible_route": True}]},
]


@pytest.mark.parametrize("design", _MALFORMED)
def test_engines_never_crash_on_malformed_input(design, packs):
    md = run_multidiscipline_checks(design, packs["dr"], packs["dc"])
    eng = run_engineering_checks(design, packs["sr"], packs["sc"]) if design.get("members") else []
    coord = run_coordination_checks(design, md + eng)
    for f in md + eng + coord:
        assert "status" in f and f["status"] in ("fail", "warning", "info", "pass")
        rs = f.get("risk_score", 0)
        assert not (math.isnan(rs) or math.isinf(rs))


def test_feature_extractors_never_emit_nan_or_inf():
    from src.traceable_copilot.ml.features import FEATURE_NAMES, features_to_vector, member_to_features
    from src.traceable_copilot.ml.space_features import building_to_features, building_to_vector

    rng = random.Random(7)
    for _ in range(300):
        member = {
            "id": "M", "type": rng.choice(["wall", "slab", "beam", "base_slab", "?"]),
            "thickness_mm": rng.choice([0, -10, 1e9, rng.uniform(100, 600)]),
            "cover_mm": rng.choice([0, -5, 1e6, rng.uniform(20, 60)]),
            "link_dia_mm": rng.choice([0, 1e6, 10]),
            "span_mm": rng.choice([0, -1, 1e12, rng.uniform(2000, 9000)]),
            "reinforcement": {"main_bar_dia_mm": rng.choice([0, -1, 1e6, 16]),
                              "layers": rng.choice([0, 1e6, 2]),
                              "bars_per_layer": rng.choice([0, 1, 1e6]),
                              "bar_spacing_mm": rng.choice([0, 1e6, 150])},
        }
        v = features_to_vector(member_to_features(member, {}))
        assert all(not (math.isnan(x) or math.isinf(x)) for x in v)
        assert len(v) == len(FEATURE_NAMES)

    for _ in range(200):
        d = {"project": {"num_storeys": rng.choice([0, 1, 50]),
                         "systems": {"panel_kva": rng.choice([0, 250]),
                                     "wc_count": rng.choice([0, 5])}},
             "rooms": [{"id": "R", "use": rng.choice(["office", "?", "corridor"]),
                        "area_m2": rng.choice([0, -5, 1e9, 100]),
                        "occupants": rng.choice([0, 1e9, 20]),
                        "glazing_area_m2": rng.choice([0, 1e9, 10]),
                        "lighting_power_w": rng.choice([0, 1e9, 1000])}]}
        vb = building_to_vector(building_to_features(d))
        assert all(not (math.isnan(x) or math.isinf(x)) for x in vb)


def test_review_is_deterministic_same_input_same_hashes():
    from src.traceable_copilot.engine_service import review_drawing

    path = str(ROOT / "data" / "multidiscipline" / "building_demo.json")
    r1 = review_drawing(path, explainer_backend="deterministic")
    r2 = review_drawing(path, explainer_backend="deterministic")
    h1 = [f.get("evidence_hash") for f in r1["findings"]]
    h2 = [f.get("evidence_hash") for f in r2["findings"]]
    assert h1 == h2 and len(h1) == len(r1["findings"])
    # same finding count and same per-discipline rollup
    assert r1["summary"]["disciplines"] == r2["summary"]["disciplines"]


def test_applicability_gating_no_spurious_findings(packs):
    # A model with only an office room must not produce drainage/ramp/structural findings.
    design = {"rooms": [{"id": "R", "use": "office", "area_m2": 100, "width_m": 8,
                         "occupants": 10}]}
    md = run_multidiscipline_checks(design, packs["dr"], packs["dc"])
    rule_ids = {f["rule_id"] for f in md}
    assert "PLUMB-DRAIN-SLOPE" not in rule_ids      # no drains supplied
    assert "ACC-RAMP-SLOPE" not in rule_ids         # no ramps supplied
    eng = run_engineering_checks(design, packs["sr"], packs["sc"])
    assert eng == []                                # no members -> no structural findings
