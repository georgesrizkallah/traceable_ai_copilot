"""Engineering-detailing checks (structural + water-retaining).

This is a second deterministic engine, parallel to the architectural
``rule_engine``, that operates on a structural model: members (walls, slabs,
beams, base slabs) with thickness, cover, reinforcement layout, joints, exposure
and materials. It encodes the kind of reasoning a detailer does in their head —
relationships *between* parameters, not single thresholds:

* whether the reinforcement layers specified physically fit the section once
  cover, links, bar diameter and minimum clear spacing are accounted for
  (the "max layers vs concrete thickness" question);
* whether bar spacing is buildable and tight enough for crack control;
* whether cover suits the exposure class;
* whether reinforcement ratios are between the minimum (anti-brittle) and the
  maximum (anti-congestion) limits;
* whether a slab/beam is deep enough to pass deflection by span/depth;
* and water-retaining detailing that lives in experience rather than code text:
  a waterstop at the wall-to-base construction joint, sat on a kicker a small
  distance above the slab (the "waterstop ~100 mm above the base slab" rule),
  a sensible minimum wall thickness, and tight crack-control spacing.

Each rule is tagged ``basis``: ``code`` (traceable to a code family) or
``good_practice`` (engineering experience, flagged as such, not as code). Every
check is *applicability-gated*: it only fires when its inputs are present, so a
partially-specified member is never falsely flagged. Findings use the same
schema as the architectural engine, so they flow through clause citation,
remediation, grounded explanation, the GUI, reports and revision diffing
unchanged.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

_WR_STRUCTURE_TYPES = {"water_tank", "watertank", "manhole", "reservoir", "tank", "wet_well", "sump"}


def _area_mm2(dia_mm: float) -> float:
    return math.pi / 4.0 * dia_mm * dia_mm


def _round(x: float | None, n: int = 1) -> float | None:
    return round(x, n) if isinstance(x, (int, float)) else x


def _rule_index(struct_rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in struct_rules.get("rules", [])}


def _is_water_retaining(design: dict[str, Any], member: dict[str, Any]) -> bool:
    if member.get("water_retaining") is not None:
        return bool(member["water_retaining"])
    st = str(design.get("project", {}).get("structure_type", "")).lower()
    return st in _WR_STRUCTURE_TYPES


def _exposure(design: dict[str, Any], member: dict[str, Any]) -> str | None:
    return member.get("exposure_class") or design.get("project", {}).get("exposure_class")


def _materials(design: dict[str, Any]) -> dict[str, float]:
    proj = design.get("project", {})
    concrete = proj.get("concrete", {}) or {}
    steel = proj.get("steel", {}) or {}
    fck = concrete.get("fck_mpa", 30.0)
    fctm = concrete.get("fctm_mpa")
    if fctm is None:
        # EC2 approximation for <= C50: fctm = 0.30 * fck^(2/3)
        fctm = 0.30 * (fck ** (2.0 / 3.0))
    return {"fck": float(fck), "fctm": float(fctm), "fyk": float(steel.get("fyk_mpa", 500.0))}


def _new_finding(rule: dict[str, Any], idx: int) -> dict[str, Any]:
    return {
        "finding_id": f"S-{idx:03d}",
        "rule_id": rule["id"],
        "rule_name": rule["name"],
        "check_type": rule["id"],
        "discipline": rule.get("discipline", "structural"),
        "basis": rule.get("basis", "code"),
        "clause_reference": rule.get("clause_reference"),
        "priority": rule.get("priority", "P3"),
        "risk_weight": rule.get("risk_weight", 50),
        "suggested_actions": [],
    }


def _finalize(f: dict[str, Any], status: str, *, measured=None, required=None, unit="",
              message="", rationale="", evidence=None, confidence=0.85,
              rule: dict[str, Any] | None = None) -> dict[str, Any]:
    f["status"] = status
    f["severity"] = status
    f["measured_value"] = measured
    f["required_value"] = required
    f["unit"] = unit
    f["message"] = message
    f["rationale"] = rationale
    f["evidence"] = evidence or {}
    f["confidence"] = confidence
    weight = f.get("risk_weight", 50)
    sev_factor = {"fail": 1.0, "warning": 0.45, "info": 0.15, "pass": 0.0}.get(status, 0.3)
    f["risk_score"] = round(weight * sev_factor * confidence, 1)
    blob = f"{f['rule_id']}|{f.get('element',{})}|{measured}|{required}|{status}"
    f["evidence_hash"] = hashlib.sha256(blob.encode()).hexdigest()[:16]
    return f


# ---------------------------------------------------------------------------
# Individual checks. Each returns a finding dict or None (not applicable).
# ---------------------------------------------------------------------------
def _check_cover(design, member, rule, idx):
    cover = member.get("cover_mm")
    rein = member.get("reinforcement", {}) or {}
    dia = rein.get("main_bar_dia_mm")
    exposure = _exposure(design, member)
    if cover is None or exposure is None:
        return None
    p = rule["params"]
    cmin_dur = p["cmin_dur"].get(exposure)
    if cmin_dur is None:
        return None
    cmin_bond = dia or 0
    cmin = max(cmin_dur, cmin_bond, p["cmin_abs_mm"])
    required = cmin + p["delta_cdev_mm"]
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type", "member"), "id": member.get("id", "?")}
    status = "pass" if cover >= required else "fail"
    msg = (f"Cover {cover:.0f} mm "
           f"{'meets' if status == 'pass' else 'is below'} the {required:.0f} mm required for "
           f"exposure {exposure}.")
    rationale = (f"For exposure {exposure}, minimum cover is max(durability {cmin_dur} mm, "
                 f"bond {cmin_bond:.0f} mm, {p['cmin_abs_mm']} mm) + Delta_cdev {p['delta_cdev_mm']} mm "
                 f"= {required:.0f} mm.")
    return _finalize(f, status, measured=_round(cover), required=_round(required), unit="mm",
                     message=msg, rationale=rationale,
                     evidence={"exposure_class": exposure, "cmin_dur": cmin_dur, "bar_dia": dia},
                     confidence=0.9)


def _bars_clear_spacing(member):
    """Return (clear_spacing_mm, centre_spacing_mm) or (None, None) if not derivable."""
    rein = member.get("reinforcement", {}) or {}
    dia = rein.get("main_bar_dia_mm")
    spacing = rein.get("bar_spacing_mm")
    if dia is None:
        return None, None
    if spacing is not None:
        return spacing - dia, spacing
    n = rein.get("bars_per_layer")
    b = member.get("width_mm")
    cover = member.get("cover_mm", 0) or 0
    link = member.get("link_dia_mm", 0) or 0
    if n and n > 1 and b:
        usable = b - 2 * cover - 2 * link - n * dia
        clear = usable / (n - 1)
        centre = clear + dia
        return clear, centre
    return None, None


def _check_bar_spacing_min(design, member, rule, idx):
    clear, _ = _bars_clear_spacing(member)
    rein = member.get("reinforcement", {}) or {}
    dia = rein.get("main_bar_dia_mm")
    if clear is None or dia is None:
        return None
    p = rule["params"]
    agg = member.get("aggregate_max_mm", design.get("project", {}).get("aggregate_max_mm", 20))
    required = max(dia, agg + p["aggregate_offset_mm"], p["min_abs_mm"])
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type", "member"), "id": member.get("id", "?")}
    status = "pass" if clear >= required else "fail"
    msg = (f"Clear bar spacing {clear:.0f} mm "
           f"{'meets' if status == 'pass' else 'is below'} the {required:.0f} mm minimum.")
    rationale = (f"Minimum clear spacing = max(bar dia {dia:.0f}, aggregate {agg}+"
                 f"{p['aggregate_offset_mm']}, {p['min_abs_mm']} mm) = {required:.0f} mm for placing "
                 f"and compacting concrete.")
    return _finalize(f, status, measured=_round(clear), required=_round(required), unit="mm",
                     message=msg, rationale=rationale,
                     evidence={"bar_dia": dia, "aggregate_max": agg}, confidence=0.85)


def _check_layers_fit(design, member, rule, idx):
    rein = member.get("reinforcement", {}) or {}
    dia = rein.get("main_bar_dia_mm")
    layers = rein.get("layers")
    h = member.get("thickness_mm")
    cover = member.get("cover_mm")
    if not (dia and layers and h and cover is not None):
        return None
    p = rule["params"]
    link = member.get("link_dia_mm", 0) or 0
    link_allowance = 2 * link if p.get("assume_links_both_faces", True) else 0
    agg = member.get("aggregate_max_mm", design.get("project", {}).get("aggregate_max_mm", 20))
    sv_min = max(dia, agg + p["aggregate_offset_mm"], p["min_vclear_abs_mm"])
    avail = h - 2 * cover - link_allowance
    n_max = int((avail + sv_min) // (dia + sv_min)) if avail > 0 else 0
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type", "member"), "id": member.get("id", "?")}
    status = "pass" if layers <= n_max else "fail"
    msg = (f"{layers} reinforcement layer(s) specified; section fits at most {n_max} "
           f"(available depth {avail:.0f} mm, layer pitch {dia + sv_min:.0f} mm).")
    rationale = (f"Available depth between cover faces = thickness {h:.0f} - 2x cover {cover:.0f} "
                 f"- links {link_allowance:.0f} = {avail:.0f} mm. With bar dia {dia:.0f} mm and "
                 f"min clear vertical spacing {sv_min:.0f} mm, max layers = "
                 f"floor((avail + s_v)/(dia + s_v)) = {n_max}.")
    return _finalize(f, status, measured=layers, required=f"<= {n_max}", unit="layers",
                     message=msg, rationale=rationale,
                     evidence={"available_depth_mm": _round(avail), "layer_pitch_mm": _round(dia + sv_min),
                               "sv_min_mm": sv_min}, confidence=0.88)


def _provided_As(member):
    rein = member.get("reinforcement", {}) or {}
    if rein.get("as_provided_mm2"):
        return float(rein["as_provided_mm2"])
    dia = rein.get("main_bar_dia_mm")
    layers = rein.get("layers")
    per = rein.get("bars_per_layer")
    if dia and layers and per:
        return layers * per * _area_mm2(dia)
    return None


def _effective_depth(member):
    h = member.get("thickness_mm")
    cover = member.get("cover_mm")
    rein = member.get("reinforcement", {}) or {}
    dia = rein.get("main_bar_dia_mm", 0) or 0
    link = member.get("link_dia_mm", 0) or 0
    if h is None or cover is None:
        return None
    return h - cover - link - dia / 2.0


def _check_rho_min(design, member, rule, idx):
    As = _provided_As(member)
    h = member.get("thickness_mm")
    b = member.get("width_mm", 1000)
    if As is None or h is None:
        return None
    mats = _materials(design)
    p = rule["params"]
    mtype = member.get("type", "")
    if mtype == "wall":
        as_min = p["wall_vertical_min_ratio"] * b * h
        basis_txt = f"wall vertical minimum {p['wall_vertical_min_ratio']:.4f}·b·h"
    else:
        d = _effective_depth(member) or (0.9 * h)
        as_min = max(p["k_fctm"] * mats["fctm"] / mats["fyk"] * b * d, p["floor_ratio"] * b * d)
        basis_txt = (f"max({p['k_fctm']}·fctm/fyk·b·d, {p['floor_ratio']}·b·d) with "
                     f"fctm {mats['fctm']:.1f}, fyk {mats['fyk']:.0f}, d {d:.0f} mm")
    f = _new_finding(rule, idx)
    f["element"] = {"type": mtype or "member", "id": member.get("id", "?")}
    status = "pass" if As >= as_min else "fail"
    msg = (f"Provided steel {As:.0f} mm² "
           f"{'meets' if status == 'pass' else 'is below'} the minimum {as_min:.0f} mm².")
    return _finalize(f, status, measured=_round(As, 0), required=_round(as_min, 0), unit="mm²",
                     message=msg, rationale=f"Minimum area from {basis_txt}.",
                     evidence={"As_provided_mm2": _round(As, 0), "width_mm": b}, confidence=0.82)


def _check_rho_max(design, member, rule, idx):
    As = _provided_As(member)
    h = member.get("thickness_mm")
    b = member.get("width_mm", 1000)
    if As is None or h is None:
        return None
    p = rule["params"]
    as_max = p["max_ratio_of_Ac"] * b * h
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type", "member"), "id": member.get("id", "?")}
    status = "pass" if As <= as_max else "warning"
    msg = (f"Provided steel {As:.0f} mm² is {'within' if status == 'pass' else 'above'} the "
           f"{p['max_ratio_of_Ac']*100:.0f}% gross-area cap ({as_max:.0f} mm²).")
    return _finalize(f, status, measured=_round(As, 0), required=f"<= {as_max:.0f}", unit="mm²",
                     message=msg,
                     rationale=f"Congestion limit = {p['max_ratio_of_Ac']:.2f}·b·h to allow casting.",
                     evidence={"As_provided_mm2": _round(As, 0)}, confidence=0.8)


def _check_span_depth(design, member, rule, idx):
    span = member.get("span_mm")
    if span is None or member.get("type") not in ("slab", "beam"):
        return None
    d = _effective_depth(member)
    if not d or d <= 0:
        return None
    p = rule["params"]
    support = member.get("support_condition", "default")
    limit = p["limit"].get(support, p["limit"]["default"])
    ratio = span / d
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type"), "id": member.get("id", "?")}
    status = "pass" if ratio <= limit else "warning"
    msg = (f"Span/depth {ratio:.1f} ({support.replace('_',' ')}) "
           f"{'is within' if status == 'pass' else 'exceeds'} the limit {limit}; "
           f"{'' if status == 'pass' else 'an explicit deflection check is needed.'}")
    return _finalize(f, status, measured=_round(ratio), required=f"<= {limit}", unit="L/d",
                     message=msg,
                     rationale=f"Effective depth d = {d:.0f} mm; deflection assumed OK if span/d <= {limit}.",
                     evidence={"span_mm": span, "d_mm": _round(d)}, confidence=0.8)


def _check_bar_spacing_max(design, member, rule, idx):
    _, centre = _bars_clear_spacing(member)
    h = member.get("thickness_mm")
    if centre is None or h is None:
        return None
    p = rule["params"]
    smax = min(p["thickness_multiple"] * h, p["abs_cap_mm"])
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type", "member"), "id": member.get("id", "?")}
    status = "pass" if centre <= smax else "warning"
    msg = (f"Bar spacing {centre:.0f} mm "
           f"{'is within' if status == 'pass' else 'exceeds'} the {smax:.0f} mm crack-control maximum.")
    return _finalize(f, status, measured=_round(centre), required=_round(smax), unit="mm",
                     message=msg,
                     rationale=f"General max spacing = min({p['thickness_multiple']}·h, {p['abs_cap_mm']} mm).",
                     evidence={"thickness_mm": h}, confidence=0.78)


def _check_wr_bar_spacing(design, member, rule, idx):
    if not _is_water_retaining(design, member):
        return None
    _, centre = _bars_clear_spacing(member)
    if centre is None:
        return None
    p = rule["params"]
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type", "member"), "id": member.get("id", "?")}
    status = "pass" if centre <= p["max_spacing_mm"] else "warning"
    msg = (f"Liquid-retaining: bar spacing {centre:.0f} mm "
           f"{'meets' if status == 'pass' else 'exceeds'} the tighter {p['max_spacing_mm']} mm "
           f"crack-control limit.")
    return _finalize(f, status, measured=_round(centre), required=_round(p["max_spacing_mm"]), unit="mm",
                     message=msg,
                     rationale="Liquid-retaining crack-width control needs closer, well-distributed bars.",
                     evidence={"water_retaining": True}, confidence=0.8)


def _wall_base_joint(member):
    for j in member.get("joints", []) or []:
        loc = str(j.get("location", "")).lower()
        if str(j.get("type", "")).lower() == "construction" and loc in (
                "wall_base", "base", "wall_to_base", "wall-base", "kicker"):
            return j
    return None


def _check_wr_waterstop(design, member, rule, idx):
    if not _is_water_retaining(design, member):
        return None
    if member.get("type") not in ("wall", "base_slab"):
        return None
    joint = _wall_base_joint(member)
    # Only applicable to members that actually have (or should have) a wall-base joint.
    if joint is None and member.get("type") != "wall":
        return None
    p = rule["params"]
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type", "wall"), "id": member.get("id", "?")}
    if joint is None:
        msg = ("Water-retaining wall has no wall-to-base construction joint defined; a waterstop "
               "detail at that joint could not be confirmed.")
        return _finalize(f, "warning", measured="no joint defined", required="waterstop at base joint",
                         message=msg, rationale="The wall-base joint is a primary leakage path in tanks/manholes.",
                         evidence={}, confidence=0.7, unit="")
    has_ws = bool(joint.get("waterstop"))
    height = joint.get("waterstop_height_above_base_mm", joint.get("kicker_height_mm"))
    if not has_ws:
        msg = "Wall-to-base construction joint has no waterstop; this is a primary leakage path."
        return _finalize(f, "fail", measured="no waterstop", required="waterstop present",
                         message=msg, rationale="Tank/manhole wall-base joints are detailed with a waterstop.",
                         evidence={"joint": joint}, confidence=0.75, unit="")
    if height is None:
        msg = "Waterstop present at the wall-base joint; its height above the slab is not stated."
        return _finalize(f, "info", measured="height not stated", required=f"{p['typical_mm']} mm typical",
                         message=msg, rationale="Confirm the waterstop sits on the kicker, clear of the slab steel.",
                         evidence={"joint": joint}, confidence=0.7, unit="")
    in_band = p["height_min_mm"] <= height <= p["height_max_mm"]
    status = "pass" if in_band else "warning"
    msg = (f"Waterstop {height:.0f} mm above the base slab "
           f"{'sits in the typical band' if in_band else 'is outside the typical band'} "
           f"({p['height_min_mm']}-{p['height_max_mm']} mm; ~{p['typical_mm']} mm typical).")
    return _finalize(f, status, measured=_round(height), required=f"{p['height_min_mm']}-{p['height_max_mm']}",
                     unit="mm", message=msg,
                     rationale="The waterstop sits on a short kicker above the slab for cover and to clear slab steel.",
                     evidence={"joint": joint}, confidence=0.78)


def _check_wr_wall_min_thk(design, member, rule, idx):
    if not _is_water_retaining(design, member) or member.get("type") != "wall":
        return None
    h = member.get("thickness_mm")
    if h is None:
        return None
    p = rule["params"]
    f = _new_finding(rule, idx)
    f["element"] = {"type": "wall", "id": member.get("id", "?")}
    status = "pass" if h >= p["min_thickness_mm"] else "warning"
    msg = (f"Water-retaining wall thickness {h:.0f} mm "
           f"{'meets' if status == 'pass' else 'is below'} the {p['min_thickness_mm']} mm practical minimum.")
    return _finalize(f, status, measured=_round(h), required=_round(p["min_thickness_mm"]), unit="mm",
                     message=msg,
                     rationale="Thin retaining walls struggle to house two layers, cover, waterstop and crack control.",
                     evidence={}, confidence=0.7)


def _check_wr_kicker(design, member, rule, idx):
    if not _is_water_retaining(design, member):
        return None
    joint = _wall_base_joint(member)
    if joint is None:
        return None
    height = joint.get("kicker_height_mm", joint.get("waterstop_height_above_base_mm"))
    if height is None:
        return None
    p = rule["params"]
    f = _new_finding(rule, idx)
    f["element"] = {"type": member.get("type", "wall"), "id": member.get("id", "?")}
    in_band = p["height_min_mm"] <= height <= p["height_max_mm"]
    status = "pass" if in_band else "info"
    msg = (f"Construction-joint kicker {height:.0f} mm "
           f"{'is in' if in_band else 'is outside'} the usual {p['height_min_mm']}-{p['height_max_mm']} mm band.")
    return _finalize(f, status, measured=_round(height), required=f"{p['height_min_mm']}-{p['height_max_mm']}",
                     unit="mm", message=msg,
                     rationale="Kickers are usually 75-150 mm to locate the shutter and keep the joint clear.",
                     evidence={}, confidence=0.7)


_HANDLERS = {
    "ST-COVER-EXPOSURE": _check_cover,
    "ST-BAR-SPACING-MIN": _check_bar_spacing_min,
    "ST-LAYERS-FIT": _check_layers_fit,
    "ST-RHO-MIN": _check_rho_min,
    "ST-RHO-MAX": _check_rho_max,
    "ST-SPAN-DEPTH": _check_span_depth,
    "ST-BAR-SPACING-MAX": _check_bar_spacing_max,
    "WR-BAR-SPACING-MAX": _check_wr_bar_spacing,
    "WR-WATERSTOP-BASE-JOINT": _check_wr_waterstop,
    "WR-WALL-MIN-THK": _check_wr_wall_min_thk,
    "WR-KICKER-HEIGHT": _check_wr_kicker,
}


def run_engineering_checks(design: dict[str, Any], struct_rules: dict[str, Any],
                           struct_clauses: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Run all applicable structural/water-retaining checks over a design's members."""
    members = design.get("members", [])
    if not members:
        return []
    rules = _rule_index(struct_rules)
    clause_index = {}
    if struct_clauses:
        clause_index = {c["reference"]: c for c in struct_clauses.get("clauses", [])}

    findings: list[dict[str, Any]] = []
    counter = 1
    for member in members:
        for rule_id, handler in _HANDLERS.items():
            rule = rules.get(rule_id)
            if not rule:
                continue
            try:
                finding = handler(design, member, rule, counter)
            except Exception:
                finding = None
            if finding is None:
                continue
            ref = finding.get("clause_reference")
            if ref and ref in clause_index:
                finding["clause"] = clause_index[ref]
            findings.append(finding)
            counter += 1
    return findings
