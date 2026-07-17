"""Building-typology library for realistic synthetic generation.

To make the engine-labelled training corpus representative of real projects
(rather than uniform noise), generation is driven by building *typologies*. Each
typology carries a realistic room programme, plausible structural grid/member
ranges, and system-load characteristics. This lets the generator emit whole
buildings — plan (rooms) and section (structural members) plus systems — that
look like an office, a school, a hospital, a car park or a water-retaining
structure, so the learned models see the correlations a real reviewer would.

These distributions are demonstration defaults, not authored from any
proprietary project; they encode generic engineering ranges.
"""

from __future__ import annotations

import random
from typing import Any

# Each typology: room uses with (area range, typical width range, occupant density m2/person),
# storey range, structural member profile, and systems profile.
TYPOLOGIES: dict[str, dict[str, Any]] = {
    "office": {
        "weight": 0.18,
        "rooms": [("office", (40, 400), (6, 18), 10), ("meeting", (15, 60), (3, 8), 3),
                  ("corridor", (20, 160), (1.1, 2.4), 0), ("lobby", (30, 120), (4, 10), 6),
                  ("electrical", (8, 24), (2.5, 4), 0), ("wc", (10, 40), (2, 5), 0)],
        "storeys": (3, 30), "grid_m": (6, 9),
        "members": {"slab_thk": (200, 350), "beam_span": (6000, 12000), "wall": False},
        "systems": {"vent_use": "office", "lpd": (8, 13), "elec_w_m2": (70, 110)},
    },
    "school": {
        "weight": 0.12,
        "rooms": [("classroom", (50, 90), (6, 9), 2), ("assembly", (200, 800), (10, 25), 0.8),
                  ("corridor", (30, 200), (1.2, 3.0), 0), ("office", (15, 60), (3, 7), 10),
                  ("wc", (12, 40), (2, 5), 0), ("plant", (10, 30), (2.5, 4), 0)],
        "storeys": (1, 4), "grid_m": (7, 9),
        "members": {"slab_thk": (200, 300), "beam_span": (7000, 9000), "wall": False},
        "systems": {"vent_use": "classroom", "lpd": (9, 14), "elec_w_m2": (50, 80)},
    },
    "hospital": {
        "weight": 0.08,
        "rooms": [("ward", (20, 60), (4, 8), 8), ("office", (12, 40), (3, 6), 10),
                  ("corridor", (40, 300), (1.5, 3.6), 0), ("plant", (20, 80), (3, 6), 0),
                  ("electrical", (12, 40), (3, 5), 0), ("assembly", (60, 200), (6, 14), 2)],
        "storeys": (2, 12), "grid_m": (7, 8),
        "members": {"slab_thk": (250, 400), "beam_span": (7000, 9000), "wall": False},
        "systems": {"vent_use": "assembly", "lpd": (9, 13), "elec_w_m2": (90, 160)},
    },
    "retail": {
        "weight": 0.12,
        "rooms": [("retail", (200, 3000), (10, 60), 4), ("corridor", (30, 250), (1.5, 6), 0),
                  ("plant", (20, 80), (3, 6), 0), ("electrical", (10, 40), (3, 5), 0),
                  ("wc", (15, 50), (2, 6), 0)],
        "storeys": (1, 3), "grid_m": (8, 12),
        "members": {"slab_thk": (250, 400), "beam_span": (8000, 14000), "wall": False},
        "systems": {"vent_use": "retail", "lpd": (12, 18), "elec_w_m2": (100, 150)},
    },
    "residential": {
        "weight": 0.15,
        "rooms": [("bedroom", (9, 25), (2.7, 5), 0), ("habitable", (12, 40), (3, 7), 0),
                  ("corridor", (8, 40), (1.0, 1.8), 0), ("wc", (4, 12), (1.5, 3), 0)],
        "storeys": (2, 25), "grid_m": (5, 8),
        "members": {"slab_thk": (180, 275), "beam_span": (4000, 8000), "wall": True},
        "systems": {"vent_use": "default", "lpd": (6, 10), "elec_w_m2": (40, 70)},
    },
    "carpark": {
        "weight": 0.08,
        "rooms": [("retail", (500, 5000), (15, 80), 40), ("corridor", (40, 200), (3, 7.5), 0),
                  ("plant", (10, 40), (3, 5), 0), ("electrical", (8, 24), (3, 5), 0)],
        "storeys": (1, 8), "grid_m": (7.5, 16),
        "members": {"slab_thk": (250, 450), "beam_span": (7500, 16000), "wall": False},
        "systems": {"vent_use": "default", "lpd": (3, 6), "elec_w_m2": (15, 35)},
    },
    "warehouse": {
        "weight": 0.07,
        "rooms": [("retail", (1000, 8000), (20, 100), 60), ("office", (20, 100), (4, 10), 12),
                  ("plant", (20, 60), (3, 6), 0), ("electrical", (10, 30), (3, 5), 0)],
        "storeys": (1, 2), "grid_m": (10, 18),
        "members": {"slab_thk": (200, 350), "beam_span": (10000, 18000), "wall": False},
        "systems": {"vent_use": "default", "lpd": (8, 14), "elec_w_m2": (40, 200)},
    },
    "water_tank": {
        "weight": 0.10,
        "rooms": [("plant", (20, 200), (4, 20), 0)],
        "storeys": (1, 1), "grid_m": (4, 8),
        "members": {"slab_thk": (250, 600), "beam_span": (0, 0), "wall": True, "water_retaining": True},
        "systems": {"vent_use": "default", "lpd": (3, 6), "elec_w_m2": (5, 20)},
    },
    "industrial": {
        "weight": 0.10,
        "rooms": [("retail", (300, 4000), (12, 60), 30), ("plant", (40, 300), (4, 12), 0),
                  ("electrical", (15, 60), (3, 6), 0), ("office", (15, 80), (3, 8), 12),
                  ("assembly", (80, 400), (8, 20), 3)],
        "storeys": (1, 3), "grid_m": (9, 16),
        "members": {"slab_thk": (250, 450), "beam_span": (9000, 16000), "wall": False},
        "systems": {"vent_use": "default", "lpd": (10, 18), "elec_w_m2": (120, 220)},
    },
}

TYPOLOGY_NAMES = list(TYPOLOGIES.keys())
_WEIGHTS = [TYPOLOGIES[t]["weight"] for t in TYPOLOGY_NAMES]


def choose_typology(rng: random.Random) -> str:
    return rng.choices(TYPOLOGY_NAMES, weights=_WEIGHTS, k=1)[0]


def typology_index(name: str) -> int:
    return TYPOLOGY_NAMES.index(name) if name in TYPOLOGY_NAMES else -1
