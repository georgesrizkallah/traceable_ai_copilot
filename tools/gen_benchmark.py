"""Expanded benchmark generator.

Authors additional evaluation cases by injecting specific, *independently
specified* defects into a known-compliant base design. The expected findings for
each case are declared from the intended defect — not by running the engine —
which keeps the benchmark a genuine external ground truth rather than a tautology.
Each case is tagged with a difficulty tier and the disciplines it exercises.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "data" / "cases"
EXPECTED = ROOT / "data" / "benchmark_expected_expanded.json"
ORIGINAL_EXPECTED = ROOT / "data" / "benchmark_expected.json"


def compliant_base(name: str) -> dict:
    return {
        "project": {"building_type": "office", "code_profile": "DEMO_AEC_STARTUP_PROFILE_V2",
                    "jurisdiction": "demo-not-legal", "design_stage": "schematic",
                    "floor_diagonal_m": 40.0, "exit_separation_m": 24.0, "name": name},
        "rooms": [
            {"id": "R1", "name": "Office A", "use": "office", "area_m2": 18.0, "width_m": 3.2,
             "length_m": 5.6, "doors": ["D1"]},
            {"id": "R2", "name": "Office B", "use": "office", "area_m2": 16.0, "width_m": 3.0,
             "length_m": 5.3, "doors": ["D2"]},
        ],
        "doors": [
            {"id": "D1", "width_m": 0.9, "connects": ["R1", "CORR-1"], "is_egress": True,
             "on_accessible_route": True},
            {"id": "D2", "width_m": 0.9, "connects": ["R2", "CORR-1"], "is_egress": True,
             "on_accessible_route": True},
            {"id": "D-EXIT", "width_m": 1.2, "connects": ["CORR-1", "EXIT-A"], "is_egress": True,
             "on_accessible_route": True},
        ],
        "corridors": [{"id": "CORR-1", "width_m": 1.3, "dead_end_length_m": 2.0}],
        "adjacency": [{"from": "R1", "to": "CORR-1", "distance_m": 8.0},
                      {"from": "R2", "to": "CORR-1", "distance_m": 8.0},
                      {"from": "CORR-1", "to": "EXIT-A", "distance_m": 5.0}],
        "egress_paths": [{"from": "R1", "to_exit": "EXIT-A", "distance_m": 13.0},
                         {"from": "R2", "to_exit": "EXIT-A", "distance_m": 13.0}],
        "exits": [{"id": "EXIT-A", "width_m": 1.2}, {"id": "EXIT-B", "width_m": 1.2}],
        "occupant_load": 20, "setbacks": {"front_m": 5.0, "rear_m": 4.0, "side_m": 3.5},
    }


def _cases() -> list[tuple[str, str, list[str], list[str], callable]]:
    """(filename, tier, disciplines, expected_check_types, mutator)."""
    out = []

    def add(fn, tier, disc, expected, mut):
        out.append((fn, tier, disc, expected, mut))

    # --- easy: single, unambiguous defect ---
    def m_area(d): d["rooms"][0]["area_m2"] = 6.5; return d
    add("case_11_undersized_room_area.json", "easy", ["architectural"],
        ["min_room_area"], m_area)

    def m_width(d): d["rooms"][0]["width_m"] = 1.9; return d
    add("case_12_narrow_room_width.json", "easy", ["architectural"],
        ["min_room_width"], m_width)

    def m_door(d): d["doors"][0]["width_m"] = 0.7; return d
    add("case_13_narrow_egress_door.json", "easy", ["architectural", "accessibility"],
        ["min_door_width", "accessible_door_width"], m_door)

    def m_corr(d): d["corridors"][0]["width_m"] = 0.9; return d
    add("case_14_narrow_corridor.json", "easy", ["architectural"],
        ["min_corridor_width"], m_corr)

    def m_setback(d): d["setbacks"]["front_m"] = 1.0; return d
    add("case_15_setback_violation.json", "easy", ["architectural"],
        ["min_setback"], m_setback)

    # --- medium: requires computed reasoning ---
    def m_travel(d):
        d["egress_paths"][0]["distance_m"] = 42.0; return d
    add("case_16_excessive_travel_distance.json", "medium", ["architectural"],
        ["max_travel_distance"], m_travel)

    def m_deadend(d): d["corridors"][0]["dead_end_length_m"] = 11.0; return d
    add("case_17_long_dead_end.json", "medium", ["architectural"],
        ["max_dead_end_corridor"], m_deadend)

    def m_unknown(d): d["rooms"][0]["use"] = "cryostasis-vault"; return d
    add("case_18_unknown_room_use.json", "medium", ["data_quality"],
        ["unknown_room_use"], m_unknown)

    def m_missing(d): d["rooms"][0].pop("width_m", None); d["rooms"][0].pop("area_m2", None); return d
    add("case_19_missing_room_fields.json", "medium", ["data_quality"],
        ["required_room_fields", "min_room_area", "min_room_width"], m_missing)

    def m_exits(d):
        # isolate the exit-count defect: ordinary offices, one exit, high explicit load,
        # short travel paths so only the exit count is non-compliant.
        d["exits"] = [{"id": "EXIT-A", "width_m": 1.2}]
        d["egress_paths"] = [{"from": "R1", "to_exit": "EXIT-A", "distance_m": 10.0},
                             {"from": "R2", "to_exit": "EXIT-A", "distance_m": 10.0}]
        d["occupant_load"] = 400
        return d
    add("case_20_insufficient_exits.json", "medium", ["architectural"],
        ["min_exit_count_by_occupancy"], m_exits)

    # --- hard: multiple simultaneous defects ---
    def m_multi(d):
        d["rooms"][0]["area_m2"] = 5.0
        d["rooms"][0]["width_m"] = 1.7
        d["doors"][0]["width_m"] = 0.68
        d["corridors"][0]["width_m"] = 0.8
        d["egress_paths"][0]["distance_m"] = 38.0
        return d
    add("case_21_multiple_defects.json", "hard",
        ["architectural", "accessibility"],
        ["min_room_area", "min_room_width", "min_door_width", "accessible_door_width",
         "min_corridor_width", "max_travel_distance"], m_multi)

    def m_disconnect(d):
        d["rooms"].append({"id": "R-ISO", "name": "Isolated", "use": "office",
                           "area_m2": 12.0, "width_m": 3.0, "length_m": 4.0, "doors": []})
        return d
    add("case_22_disconnected_room.json", "hard", ["architectural"],
        ["room_has_door", "max_computed_travel_distance", "required_room_fields"], m_disconnect)

    def m_firemeta(d):
        # an assembly room (fire-rating-relevant use) with no declared fire rating
        d["rooms"][0]["use"] = "assembly"
        d["rooms"][0]["area_m2"] = 120.0
        d["rooms"][0].pop("fire_rating_min", None)
        return d
    add("case_23_missing_fire_rating.json", "hard", ["fire"],
        ["fire_rating_presence"], m_firemeta)

    # --- negative controls: fully compliant, must produce nothing ---
    add("case_24_compliant_control_a.json", "easy", ["none"], [], lambda d: d)

    def m_clean2(d):
        d["rooms"][0]["area_m2"] = 24.0; d["doors"][0]["width_m"] = 1.0; return d
    add("case_25_compliant_control_b.json", "easy", ["none"], [], m_clean2)

    return out


def generate() -> dict:
    expected = json.loads(EXPECTED.read_text()) if EXPECTED.exists() else {}
    meta = {}
    for fn, tier, disc, exp, mut in _cases():
        design = mut(compliant_base(fn.replace(".json", "").replace("_", " ").title()))
        (CASES / fn).write_text(json.dumps(design, indent=1))
        expected[fn] = {"expected_check_types": exp}
        meta[fn] = {"tier": tier, "disciplines": disc}
    EXPECTED.write_text(json.dumps(expected, indent=1))
    (ROOT / "data" / "benchmark_meta.json").write_text(json.dumps(meta, indent=1))
    return meta


if __name__ == "__main__":
    m = generate()
    print(f"generated {len(m)} cases")
