"""Engine-labelled synthetic design dataset.

The deterministic engineering engine is the *teacher*: we sample plausible
structural members across realistic parameter ranges, run the real checks on
each, and read off the labels (does it fail, how many fails, which discipline,
worst risk). Training on these labels distils the engine's behaviour into a fast
learned surrogate that also generalises to parameter combinations between the
sampled points — and gives the unsupervised models a realistic distribution to
learn "normal" from. Labels are therefore correct by construction, not
hand-annotated, which is what makes this reproducible.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from ..engineering_checks import run_engineering_checks
from .features import FEATURE_NAMES, features_to_vector, member_to_features

_MEMBER_TYPES = ["wall", "slab", "beam", "base_slab"]
_EXPOSURES = ["X0", "XC1", "XC2", "XC3", "XC4", "XD1", "XS1", "XD2", "XD3"]
_STRUCTURE_TYPES = ["building", "water_tank", "manhole", "reservoir"]


def _root() -> Path:
    return Path(__file__).resolve().parents[3]


def _load_struct_pack() -> tuple[dict[str, Any], dict[str, Any]]:
    rules = json.loads((_root() / "data" / "struct_rules.json").read_text())
    clauses = json.loads((_root() / "data" / "struct_clause_bank.json").read_text())
    return rules, clauses


def sample_member(rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    # Roughly half the members are "designed to comply" (as a real drawing set
    # would be, mostly correct with some errors); the rest are random. This keeps
    # the learning task balanced and realistic rather than trivially fail-heavy.
    designed = rng.random() < 0.5
    mtype = rng.choice(_MEMBER_TYPES)
    structure_type = rng.choice(_STRUCTURE_TYPES)
    exposure = rng.choice(_EXPOSURES)
    fck = rng.choice([25, 30, 35, 40, 45])
    _cmin_dur = {"X0": 10, "XC1": 15, "XC2": 25, "XC3": 25, "XC4": 30,
                 "XD1": 35, "XS1": 35, "XD2": 40, "XD3": 45}

    if designed:
        dia = rng.choice([12, 16, 20])
        cover = _cmin_dur.get(exposure, 25) + rng.choice([10, 15, 20])   # >= required
        link = rng.choice([8, 10])
        thickness = rng.choice([250, 300, 350, 400, 500])
        layers = rng.choice([1, 2])
        per = rng.choice([5, 6, 7])
        spacing = rng.choice([125, 150, 175, 200])
    else:
        dia = rng.choice([10, 12, 16, 20, 25, 32])
        cover = rng.choice([20, 25, 30, 35, 40, 50])
        link = rng.choice([0, 8, 10, 12])
        thickness = rng.choice([150, 175, 200, 225, 250, 300, 350, 400, 500])
        layers = rng.choice([1, 2, 3, 4, 5])
        per = rng.choice([3, 4, 5, 6, 7, 8, 10])
        spacing = rng.choice([100, 125, 150, 175, 200, 250, 300])

    member: dict[str, Any] = {
        "id": "M",
        "type": mtype,
        "thickness_mm": thickness,
        "width_mm": 1000,
        "cover_mm": cover,
        "link_dia_mm": link,
        "reinforcement": {"main_bar_dia_mm": dia, "layers": layers,
                          "bars_per_layer": per, "bar_spacing_mm": spacing},
    }
    if mtype in ("slab", "beam"):
        if designed:
            span = rng.choice([3000, 4000, 5000])
            member["span_mm"] = span
            member["support_condition"] = rng.choice(["end_span", "interior"])
        else:
            member["span_mm"] = rng.choice([3000, 4000, 5000, 6000, 7500, 9000])
            member["support_condition"] = rng.choice(
                ["simply_supported", "end_span", "interior", "cantilever"])
    if structure_type in ("water_tank", "manhole", "reservoir") and mtype in ("wall", "base_slab"):
        waterstop = True if designed else (rng.random() < 0.6)
        height = rng.choice([100, 125]) if designed else rng.choice([0, 50, 75, 100, 125, 150, 250])
        member["joints"] = [{
            "type": "construction", "location": "wall_base",
            "waterstop": waterstop,
            "waterstop_height_above_base_mm": height if waterstop else 0,
            "kicker_height_mm": rng.choice([75, 100, 150]) if designed else rng.choice([0, 75, 100, 150, 250]),
        }]
    project = {
        "structure_type": structure_type,
        "exposure_class": exposure,
        "aggregate_max_mm": rng.choice([10, 20, 40]),
        "concrete": {"fck_mpa": fck},
        "steel": {"fyk_mpa": 500},
    }
    return member, project


def label_member(member: dict[str, Any], project: dict[str, Any],
                 struct_rules: dict[str, Any], struct_clauses: dict[str, Any]) -> dict[str, Any]:
    design = {"project": project, "members": [member]}
    findings = run_engineering_checks(design, struct_rules, struct_clauses)
    open_f = [f for f in findings if f["status"] in ("fail", "warning")]
    fails = [f for f in findings if f["status"] == "fail"]
    worst_disc = "none"
    if open_f:
        worst = max(open_f, key=lambda f: f.get("risk_score", 0) or 0)
        worst_disc = worst.get("discipline", "structural")
    max_risk = max((f.get("risk_score", 0) or 0 for f in findings), default=0.0)
    return {
        "has_fail": int(bool(fails)),
        "n_fail": len(fails),
        "n_open": len(open_f),
        "worst_discipline": worst_disc,
        "max_risk": float(max_risk),
    }


def generate_dataset(n: int = 4000, seed: int = 7) -> dict[str, Any]:
    rng = random.Random(seed)
    struct_rules, struct_clauses = _load_struct_pack()
    X: list[list[float]] = []
    y_fail: list[int] = []
    y_nfail: list[int] = []
    y_disc: list[str] = []
    y_risk: list[float] = []
    raw_members: list[dict[str, Any]] = []
    for _ in range(n):
        member, project = sample_member(rng)
        labels = label_member(member, project, struct_rules, struct_clauses)
        feats = member_to_features(member, project)
        X.append(features_to_vector(feats))
        y_fail.append(labels["has_fail"])
        y_nfail.append(labels["n_fail"])
        y_disc.append(labels["worst_discipline"])
        y_risk.append(labels["max_risk"])
        raw_members.append({"member": member, "project": project})
    return {
        "feature_names": FEATURE_NAMES,
        "X": X,
        "y_fail": y_fail,
        "y_nfail": y_nfail,
        "y_discipline": y_disc,
        "y_risk": y_risk,
        "raw": raw_members,
        "n": n,
        "seed": seed,
    }


if __name__ == "__main__":
    ds = generate_dataset(200)
    pos = sum(ds["y_fail"])
    print(f"generated {ds['n']} samples; fail rate {pos/ds['n']:.2%}; features {len(ds['feature_names'])}")
