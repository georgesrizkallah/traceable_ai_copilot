"""Multi-discipline design-review checks.

A third deterministic engine covering the disciplines a real design review spans
beyond architecture and structure: fire/life-safety, MEP (mechanical/
electrical), plumbing, accessibility and environmental/energy. It computes each
check from the design model (rooms with use/area/width plus optional
per-room systems data, and a project-level ``systems`` block) and is
applicability-gated: a check only fires when its inputs are present, so a sparse
model is never falsely flagged. Findings share the common schema, so they flow
through clause citation, grounded explanation, the GUI, reports and diffing, and
carry a ``discipline`` and a ``basis`` (code vs good practice) like the
structural engine.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

_ROUTE_DEFAULT = "default"


def _round(x, n=1):
    return round(x, n) if isinstance(x, (int, float)) else x


def _rule_index(rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in rules.get("rules", [])}


def _new(rule: dict[str, Any], idx: int) -> dict[str, Any]:
    return {
        "finding_id": f"D-{idx:03d}",
        "rule_id": rule["id"], "rule_name": rule["name"], "check_type": rule["id"],
        "discipline": rule.get("discipline", "general"), "basis": rule.get("basis", "code"),
        "clause_reference": rule.get("clause_reference"),
        "priority": rule.get("priority", "P3"), "risk_weight": rule.get("risk_weight", 50),
        "suggested_actions": [],
    }


def _fin(f, status, *, measured=None, required=None, unit="", message="", rationale="",
         evidence=None, confidence=0.82, element=None):
    f["status"] = status; f["severity"] = status
    f["measured_value"] = measured; f["required_value"] = required; f["unit"] = unit
    f["message"] = message; f["rationale"] = rationale; f["evidence"] = evidence or {}
    f["confidence"] = confidence
    if element:
        f["element"] = element
    sev = {"fail": 1.0, "warning": 0.45, "info": 0.15, "pass": 0.0}.get(status, 0.3)
    f["risk_score"] = round(f.get("risk_weight", 50) * sev * confidence, 1)
    f["evidence_hash"] = hashlib.sha256(
        f"{f['rule_id']}|{element}|{measured}|{required}|{status}".encode()).hexdigest()[:16]
    return f


def _total_area(design):
    return sum((r.get("area_m2") or 0) for r in design.get("rooms", []))


def _systems(design):
    return design.get("systems", design.get("project", {}).get("systems", {})) or {}


# ---- FIRE -----------------------------------------------------------------
def _fire_sprinkler(design, rule, idx):
    sysd = _systems(design)
    total = _total_area(design)
    storeys = design.get("project", {}).get("num_storeys")
    if total <= 0 and storeys is None:
        return None
    p = rule["params"]
    required = total > p["area_threshold_m2"] or (storeys or 0) > p["storey_threshold"]
    f = _new(rule, idx)
    el = {"type": "project", "id": "fire"}
    if not required:
        return _fin(f, "pass", measured=f"{total:.0f} m2 / {storeys or '?'} storeys",
                    required="sprinklers not triggered", message="Sprinklers not triggered by area/height thresholds.",
                    element=el, unit="")
    sprinklered = sysd.get("sprinklered")
    if sprinklered is None:
        return _fin(f, "warning", measured="provision not stated", required="sprinklers required",
                    message=f"Floor area {total:.0f} m2 / {storeys} storeys triggers sprinklers; provision not stated.",
                    element=el, rationale="Confirm an automatic sprinkler system is provided.", unit="")
    status = "pass" if sprinklered else "fail"
    return _fin(f, status, measured="sprinklered" if sprinklered else "not sprinklered",
                required="sprinklers required",
                message=("Sprinklers required and provided." if sprinklered
                         else f"Sprinklers required by area/height ({total:.0f} m2 / {storeys} storeys) but not provided."),
                element=el, confidence=0.85, unit="")


def _fire_compartment(design, rule, idx, counter):
    out = []
    p = rule["params"]
    for r in design.get("rooms", []):
        area = r.get("area_m2")
        if not area:
            continue
        use = str(r.get("use", "default"))
        cap = p["max_area_by_use"].get(use, p["max_area_by_use"]["default"])
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if area <= cap else "warning"
        out.append(_fin(f, status, measured=_round(area), required=_round(cap), unit="m2",
                        message=f"{use} compartment {r.get('id')} is {area:.0f} m2 "
                                f"({'within' if status=='pass' else 'above'} the {cap:.0f} m2 limit).",
                        element={"type": "room", "id": r.get("id")},
                        rationale="Compartment area is limited so fire is contained for the required period."))
    return out


def _fire_extinguisher(design, rule, idx):
    sysd = _systems(design)
    provided = sysd.get("extinguisher_count")
    total = _total_area(design)
    if provided is None or total <= 0:
        return None
    p = rule["params"]
    required = math.ceil(total / p["coverage_area_m2_per_unit"])
    f = _new(rule, idx)
    status = "pass" if provided >= required else "warning"
    return _fin(f, status, measured=provided, required=required, unit="units",
                message=f"{provided} extinguisher(s) provided; ~{required} needed for {total:.0f} m2.",
                element={"type": "project", "id": "fire_extinguishers"},
                rationale=f"~1 unit per {p['coverage_area_m2_per_unit']:.0f} m2 of floor.")


# ---- MEP ------------------------------------------------------------------
def _mep_ventilation(design, rule, idx, counter):
    out = []; p = rule["params"]
    for r in design.get("rooms", []):
        provided = r.get("ventilation_provided_l_s")
        area = r.get("area_m2")
        if provided is None or not area:
            continue
        use = str(r.get("use", "default"))
        rate = p["rate_l_s_per_m2_by_use"].get(use, p["rate_l_s_per_m2_by_use"]["default"])
        required = area * rate
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if provided >= required else "warning"
        out.append(_fin(f, status, measured=_round(provided), required=_round(required), unit="l/s",
                        message=f"Room {r.get('id')} ventilation {provided:.0f} l/s vs {required:.0f} l/s required.",
                        element={"type": "room", "id": r.get("id")},
                        rationale=f"{use}: {rate} l/s per m2 of floor."))
    return out


def _mep_elec_capacity(design, rule, idx):
    sysd = _systems(design)
    panel = sysd.get("panel_kva")
    if panel is None:
        return None
    p = rule["params"]
    load_w = 0.0
    for r in design.get("rooms", []):
        area = r.get("area_m2") or 0
        dens = p["load_w_per_m2_by_use"].get(str(r.get("use", "default")),
                                              p["load_w_per_m2_by_use"]["default"])
        load_w += area * dens
    est_kva = (load_w * p["diversity"]) / 1000.0 / 0.9
    if est_kva <= 0:
        return None
    f = _new(rule, idx)
    status = "pass" if panel >= est_kva else "warning"
    return _fin(f, status, measured=_round(panel), required=_round(est_kva), unit="kVA",
                message=f"Supply {panel:.0f} kVA vs estimated {est_kva:.0f} kVA demand.",
                element={"type": "project", "id": "electrical"},
                rationale=f"Load density by use x area x diversity {p['diversity']}, pf 0.9.")


def _mep_clearance(design, rule, idx, counter):
    out = []; p = rule["params"]; plant = set(p["plant_uses"])
    for r in design.get("rooms", []):
        if str(r.get("use", "")) not in plant:
            continue
        clr = r.get("equipment_clearance_m", r.get("width_m"))
        if clr is None:
            continue
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if clr >= p["min_clearance_m"] else "fail"
        out.append(_fin(f, status, measured=_round(clr), required=_round(p["min_clearance_m"]), unit="m",
                        message=f"Working clearance {clr:.2f} m at {r.get('id')} "
                                f"({'meets' if status=='pass' else 'below'} {p['min_clearance_m']} m).",
                        element={"type": "room", "id": r.get("id")},
                        rationale="Clear working space in front of electrical equipment for safe operation."))
    return out


# ---- PLUMBING -------------------------------------------------------------
def _plumb_fixtures(design, rule, idx):
    sysd = _systems(design)
    provided = sysd.get("wc_count")
    occupants = sum((r.get("occupants") or 0) for r in design.get("rooms", []))
    if provided is None or occupants <= 0:
        return None
    p = rule["params"]
    required = math.ceil(occupants / p["occupants_per_wc"])
    f = _new(rule, idx)
    status = "pass" if provided >= required else "warning"
    return _fin(f, status, measured=provided, required=required, unit="WCs",
                message=f"{provided} WC(s) for {occupants} occupants; ~{required} needed.",
                element={"type": "project", "id": "sanitary"},
                rationale=f"~1 WC per {p['occupants_per_wc']} occupants.")


def _plumb_slope(design, rule, idx, counter):
    out = []; p = rule["params"]
    for d in _systems(design).get("drains", []) or []:
        slope = d.get("slope")
        if slope is None and d.get("fall_mm") and d.get("run_m"):
            slope = (d["fall_mm"] / 1000.0) / d["run_m"]
        if slope is None:
            continue
        dia = str(int(d.get("dia_mm", 100)))
        min_slope = p["min_slope_by_dia"].get(dia, p["min_slope_by_dia"]["default"])
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if slope >= min_slope else "warning"
        out.append(_fin(f, status, measured=f"1:{(1/slope):.0f}" if slope else "—",
                        required=f"1:{(1/min_slope):.0f}", unit="",
                        message=f"Drain {d.get('id','?')} ({dia} mm) gradient 1:{(1/slope):.0f} "
                                f"vs min 1:{(1/min_slope):.0f}.",
                        element={"type": "drain", "id": d.get("id", "?")},
                        rationale="Self-cleansing gradient for gravity drainage."))
    return out


# ---- ACCESSIBILITY --------------------------------------------------------
def _acc_route_width(design, rule, idx, counter):
    out = []; p = rule["params"]; routes = set(p["route_uses"])
    for r in design.get("rooms", []):
        if str(r.get("use", "")) not in routes:
            continue
        w = r.get("width_m")
        if w is None:
            continue
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if w >= p["min_width_m"] else "fail"
        out.append(_fin(f, status, measured=_round(w, 2), required=_round(p["min_width_m"], 2), unit="m",
                        message=f"Accessible route {r.get('id')} width {w:.2f} m "
                                f"({'meets' if status=='pass' else 'below'} {p['min_width_m']} m).",
                        element={"type": "room", "id": r.get("id")},
                        rationale="Minimum clear width for wheelchair passage."))
    return out


def _acc_ramp(design, rule, idx, counter):
    out = []; p = rule["params"]
    for r in _systems(design).get("ramps", []) or []:
        slope = r.get("slope")
        if slope is None and r.get("rise_m") and r.get("run_m"):
            slope = r["rise_m"] / r["run_m"]
        if slope is None:
            continue
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if slope <= p["max_slope"] else "fail"
        out.append(_fin(f, status, measured=f"1:{(1/slope):.1f}" if slope else "—",
                        required=f"1:{(1/p['max_slope']):.0f}", unit="",
                        message=f"Ramp {r.get('id','?')} slope 1:{(1/slope):.1f} "
                                f"({'within' if status=='pass' else 'steeper than'} 1:{(1/p['max_slope']):.0f}).",
                        element={"type": "ramp", "id": r.get("id", "?")},
                        rationale="Accessible ramps limited to a maximum gradient."))
    return out


def _acc_wc(design, rule, idx):
    sysd = _systems(design)
    if "accessible_wc_count" not in sysd and not design.get("project", {}).get("public"):
        return None
    count = sysd.get("accessible_wc_count", 0)
    f = _new(rule, idx)
    status = "pass" if (count or 0) >= 1 else "fail"
    return _fin(f, status, measured=count, required=">= 1", unit="",
                message=("Accessible sanitary facility provided." if status == "pass"
                         else "No accessible sanitary facility provided."),
                element={"type": "project", "id": "accessible_wc"},
                rationale="Public buildings provide at least one accessible WC.")


def _acc_door(design, rule, idx, counter):
    out = []; p = rule["params"]
    for d in design.get("doors", []):
        w = d.get("width_m")
        if w is None or not (d.get("on_accessible_route") or d.get("is_egress")):
            continue
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if w >= p["min_clear_m"] else "warning"
        out.append(_fin(f, status, measured=_round(w, 2), required=_round(p["min_clear_m"], 2), unit="m",
                        message=f"Accessible door {d.get('id')} clear width {w:.2f} m "
                                f"({'meets' if status=='pass' else 'below'} {p['min_clear_m']} m).",
                        element={"type": "door", "id": d.get("id")},
                        rationale="Minimum clear opening for wheelchair passage."))
    return out


# ---- ENVIRONMENTAL --------------------------------------------------------
def _env_daylight(design, rule, idx, counter):
    out = []; p = rule["params"]; hab = set(p["habitable_uses"])
    for r in design.get("rooms", []):
        glz = r.get("glazing_area_m2"); area = r.get("area_m2")
        if glz is None or not area or str(r.get("use", "")) not in hab:
            continue
        frac = glz / area
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if frac >= p["min_glazing_fraction"] else "warning"
        out.append(_fin(f, status, measured=f"{frac*100:.0f}%",
                        required=f">= {p['min_glazing_fraction']*100:.0f}%", unit="",
                        message=f"Room {r.get('id')} glazing {frac*100:.0f}% of floor "
                                f"({'meets' if status=='pass' else 'below'} {p['min_glazing_fraction']*100:.0f}%).",
                        element={"type": "room", "id": r.get("id")},
                        rationale="Glazed area as a fraction of floor area for adequate daylight."))
    return out


def _env_wwr(design, rule, idx, counter):
    out = []; p = rule["params"]
    for r in design.get("rooms", []):
        glz = r.get("glazing_area_m2"); facade = r.get("facade_area_m2")
        if glz is None or not facade:
            continue
        wwr = glz / facade
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if p["min_wwr"] <= wwr <= p["max_wwr"] else "info"
        out.append(_fin(f, status, measured=f"{wwr*100:.0f}%",
                        required=f"{p['min_wwr']*100:.0f}-{p['max_wwr']*100:.0f}%", unit="",
                        message=f"Room {r.get('id')} window-to-wall {wwr*100:.0f}% "
                                f"({'in band' if status=='pass' else 'outside band'}).",
                        element={"type": "room", "id": r.get("id")},
                        rationale="WWR band balances daylight against heating/cooling load."))
    return out


def _env_lpd(design, rule, idx, counter):
    out = []; p = rule["params"]
    for r in design.get("rooms", []):
        lpw = r.get("lighting_power_w"); area = r.get("area_m2")
        if lpw is None or not area:
            continue
        lpd = lpw / area
        cap = p["max_w_per_m2_by_use"].get(str(r.get("use", "default")),
                                           p["max_w_per_m2_by_use"]["default"])
        f = _new(rule, counter[0]); counter[0] += 1
        status = "pass" if lpd <= cap else "warning"
        out.append(_fin(f, status, measured=_round(lpd), required=_round(cap), unit="W/m2",
                        message=f"Room {r.get('id')} lighting {lpd:.1f} W/m2 "
                                f"({'within' if status=='pass' else 'above'} {cap} W/m2).",
                        element={"type": "room", "id": r.get("id")},
                        rationale="Installed lighting power per m2 capped by use for energy."))
    return out


# ---- runner ---------------------------------------------------------------
def run_multidiscipline_checks(design: dict[str, Any], rules: dict[str, Any],
                               clauses: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if not design.get("rooms") and not _systems(design):
        return []
    ri = _rule_index(rules)
    clause_index = {c["reference"]: c for c in (clauses or {}).get("clauses", [])}
    counter = [1]
    findings: list[dict[str, Any]] = []

    def add(items):
        if items is None:
            return
        if isinstance(items, dict):
            items = [items]
        findings.extend(items)

    singles = {
        "FIRE-SPRINKLER-REQ": _fire_sprinkler,
        "FIRE-EXTINGUISHER-COVERAGE": _fire_extinguisher,
        "MEP-ELEC-CAPACITY": _mep_elec_capacity,
        "PLUMB-FIXTURE-COUNT": _plumb_fixtures,
        "ACC-WC-PROVISION": _acc_wc,
    }
    multis = {
        "FIRE-COMPARTMENT-AREA": _fire_compartment,
        "MEP-VENTILATION-RATE": _mep_ventilation,
        "MEP-ELEC-CLEARANCE": _mep_clearance,
        "PLUMB-DRAIN-SLOPE": _plumb_slope,
        "ACC-ROUTE-WIDTH": _acc_route_width,
        "ACC-RAMP-SLOPE": _acc_ramp,
        "ACC-DOOR-WIDTH": _acc_door,
        "ENV-DAYLIGHT": _env_daylight,
        "ENV-WWR": _env_wwr,
        "ENV-LPD": _env_lpd,
    }
    for rid, fn in singles.items():
        if rid in ri:
            try:
                add(fn(design, ri[rid], counter[0]))
                counter[0] += 1
            except Exception:
                pass
    for rid, fn in multis.items():
        if rid in ri:
            try:
                add(fn(design, ri[rid], counter[0], counter))
            except Exception:
                pass

    for f in findings:
        ref = f.get("clause_reference")
        if ref in clause_index:
            f["clause"] = clause_index[ref]
    return findings
