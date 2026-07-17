"""Capacity-based structural checks (demand vs resistance).

Wraps the Eurocode 2 analysis library into the product's finding schema: for each
member that carries design actions (M_Ed, V_Ed, N_Ed, punching load), it computes
the resistance, the utilisation, and the governing mode, then emits a finding with
the full calculation as evidence. This complements the detailing engine — that
one checks *how the steel is arranged*; this one checks *whether the section can
carry the load*.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

from . import structural_analysis as sa

_AREA = lambda dia: math.pi / 4.0 * dia * dia


def _as_provided(rein: dict[str, Any]) -> float:
    if not rein:
        return 0.0
    if rein.get("as_provided_mm2"):
        return float(rein["as_provided_mm2"])
    dia = float(rein.get("main_bar_dia_mm", 0) or 0)
    layers = float(rein.get("layers", 1) or 1)
    per = float(rein.get("bars_per_layer", 0) or 0)
    return layers * per * _AREA(dia)


def _eff_depth(m: dict[str, Any]) -> float:
    h = float(m.get("thickness_mm", 0) or 0)
    cover = float(m.get("cover_mm", 0) or 0)
    link = float(m.get("link_dia_mm", 0) or 0)
    dia = float((m.get("reinforcement") or {}).get("main_bar_dia_mm", 0) or 0)
    d = m.get("effective_depth_mm")
    return float(d) if d else max(h - cover - link - dia / 2.0, 1.0)


_K_BY_SUPPORT = {"simply_supported": 1.0, "end_span": 1.3, "interior": 1.5,
                 "cantilever": 0.4, "flat_slab": 1.2}


def _finding(idx, rule_id, name, member_id, status, *, measured, required, unit,
             message, calc, basis="code", clause="EC2", priority="P1", weight=85):
    sev = {"fail": 1.0, "warning": 0.5, "info": 0.15, "pass": 0.0}.get(status, 0.3)
    f = {
        "finding_id": f"SC-{idx:03d}", "rule_id": rule_id, "rule_name": name,
        "check_type": rule_id, "discipline": "structural", "basis": basis,
        "clause_reference": clause, "code_family": "EN 1992-1-1 (Eurocode 2)",
        "status": status, "severity": status, "priority": priority, "risk_weight": weight,
        "measured_value": measured, "required_value": required, "unit": unit,
        "message": message, "calculation": calc,
        "element": {"type": "member", "id": member_id},
        "risk_score": round(weight * sev, 1), "suggested_actions": [],
        "confidence": 0.9,
    }
    f["evidence_hash"] = hashlib.sha256(
        f"{rule_id}|{member_id}|{measured}|{required}|{status}".encode()).hexdigest()[:16]
    return f


def _status_from_util(util: float | None, warn: float = 0.85) -> str:
    if util is None:
        return "info"
    if util > 1.0:
        return "fail"
    if util > warn:
        return "warning"
    return "pass"


def run_capacity_checks(design: dict[str, Any]) -> list[dict[str, Any]]:
    members = design.get("members") or []
    proj = design.get("project", {})
    fck_default = float((proj.get("concrete") or {}).get("fck_mpa", 30) or 30)
    fyk_default = float((proj.get("steel") or {}).get("fyk_mpa", 500) or 500)
    out: list[dict[str, Any]] = []
    idx = [1]

    def nxt():
        i = idx[0]; idx[0] += 1; return i

    for m in members:
        actions = m.get("actions") or {}
        if not actions:
            continue
        mid = m.get("id", "?")
        rein = m.get("reinforcement") or {}
        b = float(m.get("width_mm", 1000) or 1000)
        h = float(m.get("thickness_mm", 0) or 0)
        d = _eff_depth(m)
        As = _as_provided(rein)
        fck = float(m.get("fck_mpa", fck_default))
        fyk = float(fyk_default)
        mtype = str(m.get("type", "")).lower()

        # --- flexure ---
        if actions.get("Med_kNm") is not None and As > 0 and d > 0:
            fr = sa.flexural_capacity(b, d, As, fck, fyk, Med_kNm=float(actions["Med_kNm"]))
            status = _status_from_util(fr.utilisation)
            if not fr.steel_yields:
                status = "fail"
            out.append(_finding(
                nxt(), "ST-FLEXURE-ULS", "Flexural capacity (ULS)", mid, status,
                measured=round(float(actions["Med_kNm"]), 1), required=round(fr.Mrd_kNm, 1),
                unit="kNm",
                message=f"M_Ed {actions['Med_kNm']:.0f} kNm vs M_Rd {fr.Mrd_kNm:.0f} kNm "
                        f"(util {fr.utilisation:.2f}, {fr.mode}).",
                calc=fr.as_dict(), clause="EC2 6.1", priority="P1", weight=92))

        # --- shear ---
        if actions.get("Ved_kN") is not None and d > 0:
            link_dia = float(m.get("link_dia_mm", 0) or 0)
            Asw = 2.0 * _AREA(link_dia) if link_dia else 0.0
            s = float(rein.get("link_spacing_mm", m.get("link_spacing_mm", 0)) or 0)
            sr = sa.shear_capacity(b, d, As, fck, fyk, Ved_kN=float(actions["Ved_kN"]),
                                   Asw_mm2=Asw, s_mm=s)
            status = _status_from_util(sr.utilisation)
            out.append(_finding(
                nxt(), "ST-SHEAR-ULS", "Shear capacity (ULS)", mid, status,
                measured=round(float(actions["Ved_kN"]), 1), required=round(sr.VRd_kN, 1),
                unit="kN",
                message=f"V_Ed {actions['Ved_kN']:.0f} kN vs V_Rd {sr.VRd_kN:.0f} kN "
                        f"({'with links' if sr.links_required else 'V_Rd,c, no links'}, "
                        f"util {sr.utilisation:.2f}).",
                calc=sr.as_dict(), clause="EC2 6.2", priority="P1", weight=90))

        # --- deflection (span/depth) ---
        span = float(m.get("span_mm", 0) or 0)
        if span and d > 0 and mtype in ("slab", "beam"):
            rho = As / (b * d) if (b and d) else 0.0
            K = _K_BY_SUPPORT.get(str(m.get("support_condition", "simply_supported")), 1.0)
            limit = sa.deflection_span_depth_limit(rho, fck, K)
            actual = span / d
            status = _status_from_util(actual / limit if limit else None)
            out.append(_finding(
                nxt(), "ST-DEFLECTION-SD", "Deflection control (span/depth)", mid, status,
                measured=round(actual, 1), required=round(limit, 1), unit="l/d",
                message=f"Span/depth {actual:.1f} vs EC2 limit {limit:.1f} "
                        f"(K={K}, rho={rho:.4f}).",
                calc={"l_d_actual": round(actual, 2), "l_d_limit": round(limit, 2),
                      "rho": round(rho, 5), "K": K}, clause="EC2 7.4.2",
                priority="P2", weight=70))

        # --- crack width (water-retaining) ---
        if m.get("water_retaining") and As > 0 and d > 0 and rein.get("main_bar_dia_mm"):
            sigma_s = float(actions.get("sigma_s_MPa", 0) or 0)
            if not sigma_s and actions.get("Med_kNm"):
                # estimate service steel stress ~ M/(As*z), with z~0.9d and quasi-perm ~0.7
                sigma_s = 0.7 * float(actions["Med_kNm"]) * 1e6 / (As * 0.9 * d)
            if sigma_s:
                cw = sa.crack_width(float(rein["main_bar_dia_mm"]), float(m.get("cover_mm", 40)),
                                    sigma_s, fck, fyk, h, d, b, As)
                limit = float(m.get("crack_limit_mm", 0.2))
                status = _status_from_util(cw["wk_mm"] / limit if limit else None)
                out.append(_finding(
                    nxt(), "WR-CRACK-WIDTH", "Crack width (water-retaining)", mid, status,
                    measured=cw["wk_mm"], required=limit, unit="mm",
                    message=f"Crack width w_k {cw['wk_mm']:.3f} mm vs limit {limit:.2f} mm "
                            f"(sigma_s {sigma_s:.0f} MPa).",
                    calc=cw, basis="code", clause="EC2 7.3.4", priority="P1", weight=88))

        # --- column axial / slenderness ---
        if actions.get("Ned_kN") is not None and mtype in ("column",):
            col = sa.column_axial_capacity(b, h, As, fck, fyk, Ned_kN=float(actions["Ned_kN"]))
            status = _status_from_util(col["utilisation"])
            out.append(_finding(
                nxt(), "ST-COLUMN-AXIAL", "Column axial capacity", mid, status,
                measured=round(float(actions["Ned_kN"]), 1), required=col["Nrd_kN"], unit="kN",
                message=f"N_Ed {actions['Ned_kN']:.0f} kN vs N_Rd {col['Nrd_kN']:.0f} kN "
                        f"(util {col['utilisation']}).",
                calc=col, clause="EC2 6.1", priority="P1", weight=90))
            if m.get("effective_length_mm"):
                sl = sa.slenderness(float(m["effective_length_mm"]), b,
                                    n=float(actions["Ned_kN"]) * 1e3 / (b * h * fck / 1.5))
                if sl["second_order_significant"]:
                    out.append(_finding(
                        nxt(), "ST-COLUMN-SLENDER", "Column slenderness", mid, "warning",
                        measured=sl["lambda"], required=sl["lambda_lim"], unit="lambda",
                        message=f"Slenderness {sl['lambda']} exceeds limit {sl['lambda_lim']}; "
                                "second-order effects significant.",
                        calc=sl, clause="EC2 5.8.3", priority="P2", weight=72))

        # --- punching shear (flat slab at column) ---
        if actions.get("punch_load_kN") is not None and mtype == "slab" and d > 0:
            cb = float(m.get("col_b_mm", 300)); chh = float(m.get("col_h_mm", 300))
            rho = As / (b * d) if (b and d) else 0.01
            pr = sa.punching_shear(float(actions["punch_load_kN"]), cb, chh, d, fck, rho_l=rho)
            status = _status_from_util(pr["utilisation"])
            out.append(_finding(
                nxt(), "ST-PUNCHING", "Punching shear", mid, status,
                measured=pr["vEd_MPa"], required=pr["vRd_c_MPa"], unit="MPa",
                message=f"Punching v_Ed {pr['vEd_MPa']:.3f} vs v_Rd,c {pr['vRd_c_MPa']:.3f} MPa "
                        f"(util {pr['utilisation']}).",
                calc=pr, clause="EC2 6.4", priority="P1", weight=88))

    return out
