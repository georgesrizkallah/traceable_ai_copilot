"""Typology-driven whole-building generator (plans + systems).

Generates realistic projects across the building typologies and labels each with
the deterministic multi-discipline engine (fire/MEP/plumbing/accessibility/
environmental). As with the structural corpus, roughly half of each building's
attributes are sampled "to comply" and half loose, so the learning task is
balanced and realistic rather than trivially fail-heavy.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from ..multidiscipline_checks import run_multidiscipline_checks
from .space_features import building_to_features, building_to_vector
from .typologies import TYPOLOGIES, choose_typology


def _root() -> Path:
    return Path(__file__).resolve().parents[3]


def _u(rng, lo, hi):
    return rng.uniform(lo, hi)


def generate_building(rng: random.Random) -> dict[str, Any]:
    tname = choose_typology(rng)
    typ = TYPOLOGIES[tname]
    designed = rng.random() < 0.5
    storeys = rng.randint(*typ["storeys"])
    n_rooms = rng.randint(3, 9)

    rooms: list[dict[str, Any]] = []
    palette = typ["rooms"]
    for i in range(n_rooms):
        use, (a_lo, a_hi), (w_lo, w_hi), occ_density = rng.choice(palette)
        area = round(_u(rng, a_lo, a_hi), 1)
        width = round(_u(rng, w_lo, w_hi), 2)
        # corridors: designed => >=1.2 m, else may be narrow
        if use in ("corridor", "lobby", "hall"):
            width = round(_u(rng, 1.2, 3.0) if designed else _u(rng, 0.9, 2.4), 2)
        room: dict[str, Any] = {"id": f"R{i+1}", "use": use, "area_m2": area, "width_m": width}
        if occ_density:
            room["occupants"] = max(1, int(area / occ_density))
        # environmental fields for habitable/occupied uses
        if use in ("office", "classroom", "assembly", "bedroom", "habitable", "retail", "ward"):
            day = _u(rng, 0.10, 0.22) if designed else _u(rng, 0.04, 0.18)
            room["glazing_area_m2"] = round(area * day, 1)
            room["facade_area_m2"] = round(area * _u(rng, 0.5, 1.2), 1)
            lpd_lo, lpd_hi = typ["systems"]["lpd"]
            lpd = _u(rng, lpd_lo - 2, lpd_lo + 1) if designed else _u(rng, lpd_lo, lpd_hi + 4)
            room["lighting_power_w"] = round(area * lpd, 0)
            rate = {"office": 1.0, "classroom": 1.5, "assembly": 2.0, "retail": 0.8}.get(use, 1.0)
            prov = area * rate * (_u(rng, 1.0, 1.3) if designed else _u(rng, 0.6, 1.2))
            room["ventilation_provided_l_s"] = round(prov, 0)
        if use in ("electrical", "plant"):
            room["equipment_clearance_m"] = round(_u(rng, 1.0, 1.6) if designed else _u(rng, 0.7, 1.4), 2)
        rooms.append(room)

    total_area = sum(r["area_m2"] for r in rooms) * max(1, storeys)
    occ = sum(r.get("occupants", 0) for r in rooms) * max(1, storeys)

    # systems: designed buildings provision adequately, others may fall short
    req_wc = max(1, occ // 25)
    systems = {
        "sprinklered": (True if designed else rng.random() < 0.5),
        "extinguisher_count": int((total_area / 200) * (_u(rng, 1.0, 1.3) if designed else _u(rng, 0.3, 1.1))),
        "panel_kva": round(total_area * 0.09 / 0.9 * (_u(rng, 1.1, 1.6) if designed else _u(rng, 0.5, 1.3)), 0),
        "wc_count": int(req_wc * (_u(rng, 1.0, 1.4) if designed else _u(rng, 0.3, 1.2))),
        "accessible_wc_count": (rng.randint(1, 3) if designed else rng.choice([0, 0, 1])),
    }
    if rng.random() < 0.6:
        ramps = []
        for i in range(rng.randint(1, 2)):
            rise = round(_u(rng, 0.3, 1.2), 2)
            # designed ramps satisfy <= 1:12 (run >= 12.5*rise); others may be steep
            run = round(rise * _u(rng, 12.5, 16) if designed else _u(rng, 2, 12), 2)
            ramps.append({"id": f"RMP{i+1}", "rise_m": rise, "run_m": run})
        systems["ramps"] = ramps
    doors = [{"id": f"D{i+1}",
              "width_m": round(_u(rng, 0.9, 1.5) if designed else _u(rng, 0.75, 1.2), 2),
              "on_accessible_route": True, "is_egress": rng.random() < 0.5}
             for i in range(rng.randint(1, 3))]

    return {
        "project": {"name": f"{tname} demo", "typology": tname, "building_type": tname,
                    "num_storeys": storeys, "public": True, "systems": systems},
        "rooms": rooms, "doors": doors, "systems": systems,
    }


def generate_building_dataset(n: int = 6000, seed: int = 11) -> dict[str, Any]:
    rng = random.Random(seed)
    rules = json.loads((_root() / "data" / "discipline_rules.json").read_text())
    clauses = json.loads((_root() / "data" / "discipline_clause_bank.json").read_text())
    X, y_fail, y_disc, y_nfail, raw = [], [], [], [], []
    for _ in range(n):
        design = generate_building(rng)
        findings = run_multidiscipline_checks(design, rules, clauses)
        fails = [f for f in findings if f["status"] == "fail"]
        openf = [f for f in findings if f["status"] in ("fail", "warning")]
        worst = "none"
        if openf:
            worst = max(openf, key=lambda f: f.get("risk_score", 0) or 0).get("discipline", "none")
        X.append(building_to_vector(building_to_features(design)))
        y_fail.append(int(bool(fails)))
        y_nfail.append(len(fails))
        y_disc.append(worst)
        raw.append(design)
    from .space_features import BUILDING_FEATURE_NAMES
    return {"feature_names": BUILDING_FEATURE_NAMES, "X": X, "y_fail": y_fail,
            "y_nfail": y_nfail, "y_discipline": y_disc, "raw": raw, "n": n, "seed": seed}


if __name__ == "__main__":
    from collections import Counter
    ds = generate_building_dataset(800)
    print("fail rate:", round(sum(ds["y_fail"]) / ds["n"], 3))
    print("worst discipline:", dict(Counter(ds["y_discipline"])))
