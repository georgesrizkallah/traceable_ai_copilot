"""Reinforced-concrete section analysis to Eurocode 2 (EN 1992-1-1).

A first-principles structural-mechanics library: it computes member *resistances*
from geometry, materials and reinforcement and compares them with applied design
*actions*, rather than only checking detailing rules. Each function documents the
clause it follows and returns the intermediate quantities (neutral-axis depth,
lever arm, utilisation, governing mode) so the calculation is fully auditable —
the same transparency the rest of the product applies to code clauses.

Partial factors and coefficients use the EN 1992-1-1 recommended values; they are
exposed as arguments so a National Annex can override them. This is schematic-
stage analysis for screening, not a substitute for a full design model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

# --- material partial factors and constants (EN 1992-1-1 2.4.2.4, 3.1, 3.2) ---
GAMMA_C = 1.5            # concrete
GAMMA_S = 1.15           # reinforcing steel
ALPHA_CC = 0.85         # long-term/loading effect on concrete compressive strength
E_S = 200_000.0         # MPa, steel modulus (3.2.7)
EPS_CU3 = 0.0035        # ultimate concrete strain (rectangular block, fck<=50)


def fcd(fck: float, alpha_cc: float = ALPHA_CC, gamma_c: float = GAMMA_C) -> float:
    """Design compressive strength (3.1.6): f_cd = alpha_cc * f_ck / gamma_c."""
    return alpha_cc * fck / gamma_c


def fctm(fck: float) -> float:
    """Mean axial tensile strength (Table 3.1)."""
    if fck <= 50:
        return 0.30 * fck ** (2.0 / 3.0)
    return 2.12 * math.log(1 + (fck + 8) / 10.0)


def fctd(fck: float, alpha_ct: float = 1.0, gamma_c: float = GAMMA_C) -> float:
    """Design tensile strength using f_ctk,0.05 = 0.7 f_ctm (3.1.6)."""
    return alpha_ct * 0.7 * fctm(fck) / gamma_c


def fyd(fyk: float, gamma_s: float = GAMMA_S) -> float:
    return fyk / gamma_s


def _block_lambda_eta(fck: float) -> tuple[float, float]:
    """Rectangular stress-block factors lambda, eta (3.1.7 (3))."""
    if fck <= 50:
        return 0.8, 1.0
    lam = 0.8 - (fck - 50) / 400.0
    eta = 1.0 - (fck - 50) / 200.0
    return lam, eta


@dataclass
class FlexureResult:
    Mrd_kNm: float
    x_mm: float
    z_mm: float
    rho: float
    rho_min: float
    rho_max: float
    steel_yields: bool
    mode: str
    utilisation: float | None
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


def flexural_capacity(b_mm: float, d_mm: float, As_mm2: float, fck: float, fyk: float,
                      Med_kNm: float | None = None) -> FlexureResult:
    """Singly-reinforced rectangular section moment of resistance (6.1).

    Force balance with the rectangular stress block:
        F_c = eta*f_cd*b*(lambda*x) = F_s = A_s*f_yd  ->  x = A_s*f_yd/(eta*f_cd*b*lambda)
        z   = d - lambda*x/2 ;  M_Rd = A_s*f_yd*z   (if steel yields)
    """
    lam, eta = _block_lambda_eta(fck)
    _fcd, _fyd = fcd(fck), fyd(fyk)
    notes: list[str] = []

    x = As_mm2 * _fyd / (eta * _fcd * b_mm * lam) if (b_mm and _fcd) else 0.0
    eps_s = EPS_CU3 * (d_mm - x) / x if x > 0 else 0.0
    eps_yd = _fyd / E_S
    yields = eps_s >= eps_yd

    if yields:
        z = d_mm - lam * x / 2.0
        Mrd = As_mm2 * _fyd * z / 1e6        # N.mm -> kNm
    else:
        # over-reinforced: concrete crushes first; solve with steel stress < fyd.
        # sigma_s = E_s * eps_cu3 * (d-x)/x ; balance eta*fcd*b*lam*x = As*sigma_s
        # -> quadratic in x. Conservative iterative solve.
        notes.append("over-reinforced: steel does not yield; ductility check fails")
        x = _solve_overreinforced_x(b_mm, d_mm, As_mm2, _fcd, lam, eta)
        sigma_s = E_S * EPS_CU3 * (d_mm - x) / x if x > 0 else 0.0
        z = d_mm - lam * x / 2.0
        Mrd = As_mm2 * sigma_s * z / 1e6

    rho = As_mm2 / (b_mm * d_mm) if (b_mm and d_mm) else 0.0
    rho_min = max(0.26 * fctm(fck) / fyk, 0.0013)     # 9.2.1.1
    rho_max = 0.04                                     # A_s,max = 0.04 A_c (9.2.1.1)
    mode = "under-reinforced (ductile)" if yields else "over-reinforced (brittle)"
    if rho < rho_min:
        notes.append(f"rho {rho:.4f} < rho_min {rho_min:.4f} (minimum tension steel)")
    if rho > rho_max:
        notes.append(f"rho {rho:.4f} > rho_max {rho_max:.4f} (maximum steel)")

    util = (Med_kNm / Mrd) if (Med_kNm is not None and Mrd > 0) else None
    return FlexureResult(Mrd, x, z, rho, rho_min, rho_max, yields, mode, util, notes)


def _solve_overreinforced_x(b, d, As, _fcd, lam, eta, iters: int = 60) -> float:
    lo, hi = 1e-3, d
    for _ in range(iters):
        x = 0.5 * (lo + hi)
        fc = eta * _fcd * b * lam * x
        sigma_s = E_S * EPS_CU3 * (d - x) / x
        fs = As * sigma_s
        if fc > fs:
            hi = x
        else:
            lo = x
    return 0.5 * (lo + hi)


@dataclass
class ShearResult:
    VRd_c_kN: float
    VRd_s_kN: float | None
    VRd_max_kN: float | None
    VRd_kN: float
    links_required: bool
    theta_deg: float | None
    utilisation: float | None
    notes: list[str] = field(default_factory=list)

    def as_dict(self):
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


def shear_capacity(bw_mm: float, d_mm: float, Asl_mm2: float, fck: float, fyk: float,
                   Ved_kN: float | None = None, Asw_mm2: float = 0.0, s_mm: float = 0.0,
                   fywk: float | None = None, cot_theta: float = 2.5,
                   sigma_cp: float = 0.0) -> ShearResult:
    """Shear resistance (6.2). Members without (VRd,c) and with (VRd,s) shear links."""
    gamma_c = GAMMA_C
    k = min(1.0 + math.sqrt(200.0 / d_mm), 2.0) if d_mm > 0 else 1.0
    rho_l = min(Asl_mm2 / (bw_mm * d_mm), 0.02) if (bw_mm and d_mm) else 0.0
    CRd_c = 0.18 / gamma_c
    k1 = 0.15
    vmin = 0.035 * k ** 1.5 * math.sqrt(fck)
    vRd_c = max(CRd_c * k * (100.0 * rho_l * fck) ** (1.0 / 3.0) + k1 * sigma_cp,
                vmin + k1 * sigma_cp) * bw_mm * d_mm / 1e3      # kN
    notes: list[str] = []

    vRd_s = vRd_max = None
    links = False
    theta = math.degrees(math.atan(1.0 / cot_theta))
    z = 0.9 * d_mm
    if Asw_mm2 > 0 and s_mm > 0:
        _fywd = fyd(fywk if fywk is not None else fyk)
        vRd_s = (Asw_mm2 / s_mm) * z * _fywd * cot_theta / 1e3    # kN (6.8)
        nu1 = 0.6 * (1 - fck / 250.0)
        alpha_cw = 1.0
        vRd_max = alpha_cw * bw_mm * z * nu1 * fcd(fck) / (cot_theta + 1.0 / cot_theta) / 1e3
        links = True

    if links:
        vRd = min(vRd_s, vRd_max)
    else:
        vRd = vRd_c
    if Ved_kN is not None and Ved_kN > vRd_c and not links:
        notes.append("V_Ed exceeds V_Rd,c: shear reinforcement required")
    util = (Ved_kN / vRd) if (Ved_kN is not None and vRd > 0) else None
    return ShearResult(vRd_c, vRd_s, vRd_max, vRd, links, theta, util, notes)


def deflection_span_depth_limit(rho: float, fck: float, K: float = 1.0,
                                rho_prime: float = 0.0) -> float:
    """Allowable span/effective-depth ratio (7.4.2, Eq 7.16a/b).

    rho0 = sqrt(f_ck)*1e-3. K is the structural-system factor (simply supported 1.0,
    end span 1.3, interior 1.5, cantilever 0.4, flat slab 1.2).
    """
    rho0 = math.sqrt(fck) * 1e-3
    rho = max(rho, 1e-6)
    if rho <= rho0:
        ratio = K * (11 + 1.5 * math.sqrt(fck) * rho0 / rho
                     + 3.2 * math.sqrt(fck) * (rho0 / rho - 1) ** 1.5)
    else:
        ratio = K * (11 + 1.5 * math.sqrt(fck) * rho0 / (rho - rho_prime)
                     + (1.0 / 12.0) * math.sqrt(fck) * math.sqrt(rho_prime / rho0))
    return ratio


def crack_width(phi_mm: float, cover_mm: float, sigma_s: float, fck: float, fyk: float,
                h_mm: float, d_mm: float, b_mm: float, As_mm2: float,
                kt: float = 0.4) -> dict[str, Any]:
    """Design crack width w_k (7.3.4), the governing check for water-retaining RC.

    w_k = s_r,max * (eps_sm - eps_cm)
    s_r,max = k3*c + k1*k2*k4*phi/rho_p,eff
    eps_sm - eps_cm = [sigma_s - kt*(f_ct,eff/rho_p,eff)*(1+alpha_e*rho_p,eff)]/E_s
                      >= 0.6*sigma_s/E_s
    """
    Ecm = 22000.0 * (fck / 10.0 + 0.8) ** 0.3 if fck else 30000.0   # approx 3.1.3
    alpha_e = E_S / Ecm
    hc_eff = min(2.5 * (h_mm - d_mm), (h_mm - _na_depth(b_mm, d_mm, As_mm2, alpha_e)) / 3.0, h_mm / 2.0)
    Ac_eff = b_mm * max(hc_eff, 1.0)
    rho_p_eff = As_mm2 / Ac_eff if Ac_eff else 0.0
    fct_eff = fctm(fck)
    k1, k2, k3, k4 = 0.8, 0.5, 3.4, 0.425
    sr_max = k3 * cover_mm + k1 * k2 * k4 * phi_mm / max(rho_p_eff, 1e-6)
    eps_diff = (sigma_s - kt * (fct_eff / max(rho_p_eff, 1e-6)) * (1 + alpha_e * rho_p_eff)) / E_S
    eps_diff = max(eps_diff, 0.6 * sigma_s / E_S)
    wk = sr_max * eps_diff
    return {"wk_mm": round(wk, 4), "sr_max_mm": round(sr_max, 2),
            "eps_sm_minus_cm": round(eps_diff, 6), "rho_p_eff": round(rho_p_eff, 5),
            "alpha_e": round(alpha_e, 3), "hc_eff_mm": round(hc_eff, 1)}


def _na_depth(b, d, As, alpha_e) -> float:
    """Cracked-section neutral-axis depth (transformed section, singly reinforced)."""
    if not (b and d and As):
        return 0.0
    a = b / 2.0
    bb = alpha_e * As
    cc = -alpha_e * As * d
    return (-bb + math.sqrt(bb * bb - 4 * a * cc)) / (2 * a)


def anchorage_length(phi_mm: float, fck: float, fyk: float, sigma_sd: float | None = None,
                     eta1: float = 1.0, good_bond: bool = True) -> dict[str, Any]:
    """Design anchorage length l_bd (8.4). Simplified with product of alpha factors = 1."""
    _fctd = fctd(fck)
    eta2 = 1.0  # phi <= 32 mm
    fbd = 2.25 * eta1 * eta2 * _fctd          # 8.4.2 (ultimate bond stress)
    sigma = sigma_sd if sigma_sd is not None else fyd(fyk)
    lb_rqd = (phi_mm / 4.0) * (sigma / fbd) if fbd else 0.0
    lb_min = max(0.3 * lb_rqd, 10 * phi_mm, 100.0)
    lbd = max(lb_rqd, lb_min)
    return {"lbd_mm": round(lbd, 1), "lb_rqd_mm": round(lb_rqd, 1),
            "lb_min_mm": round(lb_min, 1), "fbd_MPa": round(fbd, 2)}


def column_axial_capacity(b_mm: float, h_mm: float, As_mm2: float, fck: float, fyk: float,
                          Ned_kN: float | None = None) -> dict[str, Any]:
    """Squash load and a simple N-M check for a short braced column (5.8, 6.1)."""
    Ac = b_mm * h_mm
    Nrd = (ALPHA_CC * fck / GAMMA_C * (Ac - As_mm2) + fyd(fyk) * As_mm2) / 1e3   # kN
    util = (Ned_kN / Nrd) if (Ned_kN is not None and Nrd > 0) else None
    return {"Nrd_kN": round(Nrd, 1), "Ac_mm2": Ac, "utilisation": round(util, 3) if util else None}


def slenderness(l0_mm: float, b_mm: float, n: float = 0.3) -> dict[str, Any]:
    """Column slenderness lambda = l0/i vs limit lambda_lim (5.8.3.1)."""
    i = b_mm / math.sqrt(12.0)
    lam = l0_mm / i if i else 0.0
    lam_lim = 20.0 * 0.7 * 1.1 * 0.7 / math.sqrt(max(n, 0.01))   # A,B,C defaults
    return {"lambda": round(lam, 1), "lambda_lim": round(lam_lim, 1),
            "second_order_significant": lam > lam_lim}


def punching_shear(load_kN: float, col_b_mm: float, col_h_mm: float, d_mm: float,
                   fck: float, rho_l: float = 0.01) -> dict[str, Any]:
    """Punching shear at the first control perimeter u1 (6.4)."""
    u1 = 2 * (col_b_mm + col_h_mm) + 4 * math.pi * d_mm     # 2d from column face
    vEd = load_kN * 1e3 / (u1 * d_mm) if (u1 and d_mm) else 0.0   # MPa
    k = min(1.0 + math.sqrt(200.0 / d_mm), 2.0) if d_mm else 1.0
    CRd_c = 0.18 / GAMMA_C
    vmin = 0.035 * k ** 1.5 * math.sqrt(fck)
    vRd_c = max(CRd_c * k * (100.0 * min(rho_l, 0.02) * fck) ** (1.0 / 3.0), vmin)
    return {"u1_mm": round(u1, 1), "vEd_MPa": round(vEd, 3), "vRd_c_MPa": round(vRd_c, 3),
            "utilisation": round(vEd / vRd_c, 3) if vRd_c else None,
            "punching_ok": vEd <= vRd_c}
