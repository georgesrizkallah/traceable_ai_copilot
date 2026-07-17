"""Cross-discipline coordination checks.

Per-discipline rules catch problems inside one discipline. The errors that
actually drive RFIs, change orders and site delays usually live *between*
disciplines: a door that must satisfy both egress and accessibility, a fire
compartment that depends on a structural wall whose rating nobody declared, a
sprinkler system with no suppression-water supply, ducts crossing a fire boundary
with no damper. This engine runs after the architectural, structural and
multi-discipline engines and reasons over the design model *and* their combined
findings to surface those interface conflicts. Each coordination finding records
the disciplines it spans, so a coordinator can see exactly which two trades must
talk. Coordination logic is good-practice/interface reasoning, tagged as such.
"""

from __future__ import annotations

import hashlib
from typing import Any

DISCIPLINE = "coordination"


def _new(rule_id: str, name: str, idx: int, involves: list[str], priority="P2", weight=70):
    return {
        "finding_id": f"X-{idx:03d}", "rule_id": rule_id, "rule_name": name,
        "check_type": rule_id, "discipline": DISCIPLINE, "basis": "coordination",
        "disciplines_involved": involves, "priority": priority, "risk_weight": weight,
        "suggested_actions": [],
    }


def _fin(f, status, *, measured=None, required=None, unit="", message="", conflict="",
         element=None, confidence=0.8):
    f["status"] = status; f["severity"] = status
    f["measured_value"] = measured; f["required_value"] = required; f["unit"] = unit
    f["message"] = message; f["conflict"] = conflict
    f["rationale"] = conflict
    f["confidence"] = confidence
    if element:
        f["element"] = element
    sev = {"fail": 1.0, "warning": 0.5, "info": 0.18, "pass": 0.0}.get(status, 0.3)
    f["risk_score"] = round(f.get("risk_weight", 70) * sev * confidence, 1)
    f["evidence_hash"] = hashlib.sha256(
        f"{f['rule_id']}|{element}|{measured}|{required}|{status}".encode()).hexdigest()[:16]
    return f


def _systems(design):
    return design.get("systems", design.get("project", {}).get("systems", {})) or {}


def _has_open(findings, rule_id):
    return [f for f in findings if f.get("rule_id") == rule_id and f.get("status") in ("fail", "warning")]


# --- coordination checks ---------------------------------------------------
def _door_egress_accessibility(design, findings, idx):
    """A door serving both egress and an accessible route must meet the stricter width."""
    out = []
    egress_min, acc_min = 0.85, 0.85   # demo: accessible 850 mm governs both
    for d in design.get("doors", []):
        w = d.get("width_m")
        if w is None:
            continue
        if d.get("is_egress") and d.get("on_accessible_route"):
            need = max(egress_min, acc_min)
            f = _new("COORD-DOOR-EGRESS-ACCESS", "Egress door on accessible route meets stricter width",
                     idx[0], ["fire", "accessibility"], weight=72); idx[0] += 1
            status = "pass" if w >= need else "fail"
            out.append(_fin(f, status, measured=round(w, 2), required=need, unit="m",
                            message=f"Door {d.get('id')} serves both egress and an accessible route; "
                                    f"clear width {w:.2f} m vs stricter {need:.2f} m.",
                            conflict="Egress and accessibility both govern this door; it must satisfy "
                                     "the larger requirement, not either one alone.",
                            element={"type": "door", "id": d.get("id")}))
    return out


def _sprinkler_water_supply(design, findings, idx):
    """If a sprinkler system is required/declared, a suppression-water supply must exist."""
    sysd = _systems(design)
    required_findings = _has_open(findings, "FIRE-SPRINKLER-REQ")
    declared = sysd.get("sprinklered")
    if not (required_findings or declared):
        return []
    supply = sysd.get("water_supply_lpm") or sysd.get("suppression_tank_l")
    f = _new("COORD-SPRINKLER-WATER", "Sprinkler system has a suppression-water supply",
             idx[0], ["fire", "plumbing"], priority="P1", weight=85); idx[0] += 1
    if supply:
        return [_fin(f, "pass", measured=f"{supply}", required="supply present", unit="",
                     message="Sprinkler system has a declared suppression-water supply.",
                     conflict="", element={"type": "project", "id": "suppression"})]
    return [_fin(f, "fail", measured="none declared", required="supply required", unit="",
                 message="A sprinkler system is required/declared but no suppression-water supply "
                         "(tank or flow) is provided.",
                 conflict="Fire suppression depends on a plumbing/public-health water supply; the "
                          "two disciplines must be coordinated or the system cannot function.",
                 element={"type": "project", "id": "suppression"})]


def _mep_equipment_vs_panel(design, findings, idx):
    """Sum explicit MEP equipment loads and compare against electrical capacity."""
    sysd = _systems(design)
    equipment = sysd.get("equipment") or []
    panel = sysd.get("panel_kva")
    if not equipment or panel is None:
        return []
    total_kw = sum((e.get("load_kw") or 0) for e in equipment)
    est_kva = total_kw / 0.9
    f = _new("COORD-MEP-EQUIPMENT-LOAD", "Electrical capacity covers connected equipment",
             idx[0], ["mep", "mep"], weight=70); idx[0] += 1
    status = "pass" if panel >= est_kva else "fail"
    return [_fin(f, status, measured=round(panel, 1), required=round(est_kva, 1), unit="kVA",
                 message=f"Connected equipment {total_kw:.0f} kW (~{est_kva:.0f} kVA) vs supply {panel:.0f} kVA.",
                 conflict="The scheduled equipment (mechanical/process) defines the electrical demand; "
                          "the two MEP sub-disciplines must reconcile before the board is sized.",
                 element={"type": "project", "id": "electrical"})]


def _duct_fire_damper(design, findings, idx):
    """Ducts crossing a fire-compartment boundary require fire dampers."""
    sysd = _systems(design)
    ducts = sysd.get("ducts") or []
    compartment_issues = _has_open(findings, "FIRE-COMPARTMENT-AREA")
    crossing = [d for d in ducts if d.get("crosses_compartment")]
    if not crossing:
        return []
    out = []
    for d in crossing:
        f = _new("COORD-DUCT-FIRE-DAMPER", "Duct crossing fire boundary has a fire damper",
                 idx[0], ["mep", "fire"], weight=75); idx[0] += 1
        has_damper = bool(d.get("fire_damper"))
        status = "pass" if has_damper else "fail"
        out.append(_fin(f, status, measured="damper" if has_damper else "no damper",
                        required="fire damper", unit="",
                        message=f"Duct {d.get('id','?')} crosses a fire-compartment boundary "
                                f"{'with' if has_damper else 'without'} a fire damper.",
                        conflict="A mechanical duct penetrating a fire boundary breaches "
                                 "compartmentation unless a fire damper is coordinated at the crossing.",
                        element={"type": "duct", "id": d.get("id", "?")}))
    return out


def _fire_compartment_structure(design, findings, idx):
    """Oversize fire compartments must be subdivided by fire-rated structural walls."""
    if not _has_open(findings, "FIRE-COMPARTMENT-AREA"):
        return []
    members = design.get("members") or []
    walls = [m for m in members if m.get("type") == "wall"]
    if not members:
        return []
    rated = [w for w in walls if w.get("fire_rating_min") or w.get("fire_rating")]
    f = _new("COORD-FIRE-STRUCT-COMPARTMENT", "Compartment boundaries are fire-rated structural walls",
             idx[0], ["fire", "structural"], weight=78); idx[0] += 1
    if walls and rated:
        return [_fin(f, "pass", measured=f"{len(rated)}/{len(walls)} walls rated",
                     required="rated walls", unit="",
                     message="Fire-compartment subdivision is supported by fire-rated structural walls.",
                     conflict="", element={"type": "project", "id": "compartmentation"})]
    return [_fin(f, "warning", measured=f"{len(rated)}/{len(walls)} walls rated",
                 required="declared fire rating", unit="",
                 message="An oversize fire compartment needs subdivision, but the structural walls "
                         "carry no declared fire rating.",
                 conflict="Fire compartmentation relies on the structural walls achieving a fire "
                          "rating; structural and fire engineering must confirm the wall ratings.",
                 element={"type": "project", "id": "compartmentation"})]


def _storey_consistency(design, findings, idx):
    """Storey count declared by the project vs levels referenced by elements."""
    proj = design.get("project", {})
    declared = proj.get("num_storeys")
    if not declared:
        return []
    levels = []
    for r in design.get("rooms", []):
        if r.get("level") is not None:
            levels.append(r["level"])
    for m in design.get("members", []):
        if m.get("level") is not None:
            levels.append(m["level"])
    if not levels:
        return []
    max_level = max(levels)
    f = _new("COORD-STOREY-CONSISTENCY", "Element levels consistent with declared storeys",
             idx[0], ["architectural", "structural"], priority="P3", weight=50); idx[0] += 1
    status = "pass" if max_level <= declared else "warning"
    return [_fin(f, status, measured=max_level, required=f"<= {declared}", unit="level",
                 message=f"Highest element level {max_level} vs {declared} declared storeys.",
                 conflict="" if status == "pass" else
                 "Elements are placed above the declared storey count; the model and the project "
                 "data disagree on building height.",
                 element={"type": "project", "id": "storeys"})]


def run_coordination_checks(design: dict[str, Any], findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reason over the design and the combined discipline findings to find interface conflicts."""
    idx = [1]
    out: list[dict[str, Any]] = []
    for fn in (_door_egress_accessibility, _sprinkler_water_supply, _mep_equipment_vs_panel,
               _duct_fire_damper, _fire_compartment_structure, _storey_consistency):
        try:
            out.extend(fn(design, findings, idx))
        except Exception:
            pass
    return out
