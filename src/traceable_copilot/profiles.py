"""Multi-jurisdiction code profiles.

Building codes share structure but differ in numbers: sprinkler area triggers,
accessible widths, ventilation rates, cover for exposure, occupant ratios. Rather
than fork the rulepacks per jurisdiction, a *profile* overlays threshold overrides
onto the shared rules at load time, keyed by rule id. The engine, findings,
citations and ML stay identical; only the numbers move. Profiles are demonstration
overlays, clearly labelled, not authored legal code — substitute licensed values
before real use.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any


def _profiles_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "profiles"


def list_profiles() -> list[dict[str, str]]:
    out = []
    d = _profiles_dir()
    if not d.exists():
        return out
    for p in sorted(d.glob("*.json")):
        try:
            data = json.loads(p.read_text())
            out.append({"profile_id": data.get("profile_id", p.stem),
                        "jurisdiction": data.get("jurisdiction", ""),
                        "description": data.get("description", "")})
        except Exception:
            continue
    return out


def load_profile(profile_id: str | None) -> dict[str, Any] | None:
    if not profile_id:
        return None
    path = _profiles_dir() / f"{profile_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def apply_profile(rules: dict[str, Any], pack_name: str, profile: dict[str, Any] | None) -> dict[str, Any]:
    """Return a copy of `rules` with this profile's parameter overrides applied to the
    given pack (e.g. 'discipline_rules', 'struct_rules'). Non-destructive."""
    if not profile or not rules:
        return rules
    overrides = (profile.get("overrides") or {}).get(pack_name) or {}
    if not overrides:
        return rules
    out = copy.deepcopy(rules)
    by_id = {r.get("id"): r for r in out.get("rules", [])}
    for rule_id, params in overrides.items():
        r = by_id.get(rule_id)
        if not r:
            continue
        if isinstance(params, dict):
            base = r.setdefault("params", {})
            for k, v in params.items():
                # nested dict params (e.g. max_area_by_use) merge shallowly
                if isinstance(v, dict) and isinstance(base.get(k), dict):
                    base[k].update(v)
                else:
                    base[k] = v
    out.setdefault("_meta", {})["active_profile"] = profile.get("profile_id")
    return out
