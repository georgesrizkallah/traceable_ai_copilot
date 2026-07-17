"""Steel member and connection checks (demonstration, EN 1993-based).

Implements the closed-form verifications of Eurocode 3 that an engineer performs at
scheme design for rolled I-sections, with every number reproducible by hand:

* **Cross-section classification** (EN 1993-1-1 5.5 / Table 5.2): web in bending
  c/t <= 72e / 83e / 124e and flange outstand c/t <= 9e / 10e / 14e with
  e = sqrt(235/fy). Class 4 sections are failed for the plastic checks below rather
  than silently accepted.
* **Bending** (6.2.5): Mc,Rd = Wpl,y fy / gM0 (class 1/2).
* **Shear** (6.2.6): Vpl,Rd = Av (fy/sqrt(3)) / gM0 with the rolled-section shear
  area Av = A - 2 b tf + (tw + 2 r) tf.
* **Flexural buckling** (6.3.1): Ncr = pi^2 E I / Lcr^2, non-dimensional slenderness,
  imperfection factor from the buckling-curve selection of Table 6.2 (h/b and axis),
  chi, and Nb,Rd = chi A fy / gM1. Verified against the standard result for an
  HEB 200 in S355 at Lcr = 3.5 m (Nb,Rd = 1655 kN).
* **Combined N + M** (conservative linear interaction, stated as such).
* **Bolts in shear** (EN 1993-1-8 Table 3.4): Fv,Rd = av fub As / gM2 — M20 8.8
  single shear reproduces the tabulated 94.1 kN.
* **Fillet welds** (4.5.3.3 simplified): Fw,Rd = a l fu / (sqrt(3) bw gM2).

* **Lateral-torsional buckling** (6.3.2.2, general method): for an unrestrained
  beam with a stated unbraced length, Mcr = C1 (pi^2 E Iz / L^2)
  sqrt(Iw/Iz + L^2 G It / (pi^2 E Iz)) with C1 = 1.0 (uniform moment — the lower
  bound for any moment gradient, stated as conservative), lambda_LT, the curve-a/b
  imperfection factor by h/b (Table 6.4), chi_LT and Mb,Rd = chi_LT Wpl fy / gM1.
  Torsion properties are *derived from the plate geometry*, not tabulated: the
  warping constant Iw = Iz (h - tf)^2 / 4 reproduces published table values within
  ~1% (IPE300: 1.263e11 vs 1.259e11 mm^6), and the thin-walled torsion constant
  It = (2 b tf^3 + hw tw^3)/3 under-estimates rolled values by ~20-30% (fillets
  ignored), which under-estimates Mcr and is therefore conservative — no new
  tabulated data enters the library. Hand-verified: IPE300 S355 at L = 6 m gives
  Mcr = 83.1 kNm, chi_LT = 0.320, Mb,Rd = 71.3 kNm.

**Honesty boundary — lateral-torsional buckling.** A beam declared ``restrained``
is checked in plain bending, which is then the governing plastic check. An
unrestrained beam with a stated length is now *verified* against Mb,Rd as above.
The boundary that remains: a beam with neither a restraint statement nor an
unbraced length cannot have Mcr computed, and is reported by the Steel Reviewer as
"LTB not verified" (missing information, High), never silently passed.

Section properties are the published tabulated values for common IPE / HEA / HEB
rolled sections; the test suite asserts their internal consistency (radius of
gyration against I/A, area against the plate geometry) so a transcription error
cannot hide. Partial factors are demonstration values tagged not-legal-code.
"""
from __future__ import annotations

import math
from typing import Any

GAMMA_M0 = 1.0
GAMMA_M1 = 1.0
GAMMA_M2 = 1.25
E_STEEL = 210000.0  # N/mm2
G_STEEL = E_STEEL / (2.0 * (1.0 + 0.3))  # 80769 N/mm2 (EN 1993-1-1 3.2.6, nu = 0.3)

# fy / fu by grade (EN 10025 nominal, t <= 40 mm; demonstration values)
STEEL_GRADES = {"S235": (235.0, 360.0), "S275": (275.0, 430.0), "S355": (355.0, 490.0)}

# name: h, b, tw, tf, r  (mm),  A (mm2), Iy (mm4), Wpl,y (mm3), Iz (mm4)
SECTIONS: dict[str, dict[str, float]] = {
    "IPE200": {"h": 200, "b": 100, "tw": 5.6, "tf": 8.5, "r": 12,
               "A": 2850, "Iy": 1943e4, "Wpl": 220.6e3, "Iz": 142.4e4},
    "IPE240": {"h": 240, "b": 120, "tw": 6.2, "tf": 9.8, "r": 15,
               "A": 3910, "Iy": 3892e4, "Wpl": 366.6e3, "Iz": 283.6e4},
    "IPE300": {"h": 300, "b": 150, "tw": 7.1, "tf": 10.7, "r": 15,
               "A": 5380, "Iy": 8356e4, "Wpl": 628.4e3, "Iz": 603.8e4},
    "IPE360": {"h": 360, "b": 170, "tw": 8.0, "tf": 12.7, "r": 18,
               "A": 7270, "Iy": 16270e4, "Wpl": 1019e3, "Iz": 1043e4},
    "IPE400": {"h": 400, "b": 180, "tw": 8.6, "tf": 13.5, "r": 21,
               "A": 8450, "Iy": 23130e4, "Wpl": 1307e3, "Iz": 1318e4},
    "IPE500": {"h": 500, "b": 200, "tw": 10.2, "tf": 16.0, "r": 21,
               "A": 11550, "Iy": 48200e4, "Wpl": 2194e3, "Iz": 2142e4},
    "HEA200": {"h": 190, "b": 200, "tw": 6.5, "tf": 10.0, "r": 18,
               "A": 5380, "Iy": 3692e4, "Wpl": 429.5e3, "Iz": 1336e4},
    "HEA300": {"h": 290, "b": 300, "tw": 8.5, "tf": 14.0, "r": 27,
               "A": 11250, "Iy": 18260e4, "Wpl": 1383e3, "Iz": 6310e4},
    "HEB200": {"h": 200, "b": 200, "tw": 9.0, "tf": 15.0, "r": 18,
               "A": 7810, "Iy": 5696e4, "Wpl": 642.5e3, "Iz": 2003e4},
    "HEB300": {"h": 300, "b": 300, "tw": 11.0, "tf": 19.0, "r": 27,
               "A": 14910, "Iy": 25170e4, "Wpl": 1869e3, "Iz": 8563e4},
}


def shear_area(sec: dict[str, float]) -> float:
    """Av for a rolled I-section loaded parallel to the web (EN 1993-1-1 6.2.6(3))."""
    return sec["A"] - 2 * sec["b"] * sec["tf"] + (sec["tw"] + 2 * sec["r"]) * sec["tf"]


def classify(sec: dict[str, float], fy: float) -> int:
    """Cross-section class in pure bending (worst of web and flange)."""
    eps = math.sqrt(235.0 / fy)
    c_web = sec["h"] - 2 * sec["tf"] - 2 * sec["r"]
    web_ct = c_web / sec["tw"]
    web_cls = 1 if web_ct <= 72 * eps else 2 if web_ct <= 83 * eps else \
        3 if web_ct <= 124 * eps else 4
    c_fl = (sec["b"] - sec["tw"] - 2 * sec["r"]) / 2
    fl_ct = c_fl / sec["tf"]
    fl_cls = 1 if fl_ct <= 9 * eps else 2 if fl_ct <= 10 * eps else \
        3 if fl_ct <= 14 * eps else 4
    return max(web_cls, fl_cls)


def _buckling_curve_alpha(sec: dict[str, float], axis: str) -> float:
    """Imperfection factor per Table 6.2 (rolled I, tf <= 40 mm)."""
    hb = sec["h"] / sec["b"]
    if hb > 1.2:
        curve = "a" if axis == "y" else "b"
    else:
        curve = "b" if axis == "y" else "c"
    return {"a": 0.21, "b": 0.34, "c": 0.49, "d": 0.76}[curve]


def buckling_resistance(sec: dict[str, float], fy: float, lcr_mm: float,
                        axis: str = "z") -> dict[str, float]:
    inertia = sec["Iz"] if axis == "z" else sec["Iy"]
    ncr = math.pi ** 2 * E_STEEL * inertia / lcr_mm ** 2
    lam = math.sqrt(sec["A"] * fy / ncr)
    alpha = _buckling_curve_alpha(sec, axis)
    phi = 0.5 * (1 + alpha * (lam - 0.2) + lam ** 2)
    chi = min(1.0, 1.0 / (phi + math.sqrt(max(phi ** 2 - lam ** 2, 0.0))))
    nb_rd = chi * sec["A"] * fy / GAMMA_M1
    return {"Ncr_kN": ncr / 1e3, "lambda_bar": lam, "chi": chi, "Nb_Rd_kN": nb_rd / 1e3}


def bending_resistance(sec: dict[str, float], fy: float) -> float:
    return sec["Wpl"] * fy / GAMMA_M0 / 1e6      # kNm


def torsion_properties(sec: dict[str, float]) -> dict[str, float]:
    """St-Venant and warping constants derived from the plate geometry (doubly
    symmetric I). Iw = Iz (h - tf)^2 / 4 matches published tables within ~1%;
    thin-walled It = (2 b tf^3 + hw tw^3)/3 ignores fillets and under-estimates
    rolled values by ~20-30%, which under-estimates Mcr: conservative by
    construction, and no tabulated constants need to be trusted."""
    hw = sec["h"] - 2.0 * sec["tf"]
    it = (2.0 * sec["b"] * sec["tf"] ** 3 + hw * sec["tw"] ** 3) / 3.0
    iw = sec["Iz"] * (sec["h"] - sec["tf"]) ** 2 / 4.0
    return {"It_mm4": it, "Iw_mm6": iw}


def ltb_resistance(sec: dict[str, float], fy: float, l_mm: float,
                   c1: float = 1.0) -> dict[str, float]:
    """Lateral-torsional buckling per EN 1993-1-1 6.3.2.2 (general method).

    Mcr for a doubly symmetric section, fork supports, load through the shear
    centre; C1 = 1.0 is the uniform-moment lower bound for any moment gradient.
    Curve per Table 6.4 (rolled I: h/b <= 2 -> a, else b). If lambda_LT <= 0.2
    LTB may be ignored (6.3.2.2(4)) and chi_LT = 1.0 is returned.
    """
    tp = torsion_properties(sec)
    stiff = math.pi ** 2 * E_STEEL * sec["Iz"] / l_mm ** 2
    mcr = c1 * stiff * math.sqrt(tp["Iw_mm6"] / sec["Iz"]
                                 + l_mm ** 2 * G_STEEL * tp["It_mm4"]
                                 / (math.pi ** 2 * E_STEEL * sec["Iz"]))
    lam = math.sqrt(sec["Wpl"] * fy / mcr)
    alpha = 0.21 if sec["h"] / sec["b"] <= 2.0 else 0.34
    if lam <= 0.2:
        chi = 1.0
    else:
        phi = 0.5 * (1.0 + alpha * (lam - 0.2) + lam ** 2)
        chi = min(1.0, 1.0 / (phi + math.sqrt(max(phi ** 2 - lam ** 2, 0.0))))
    mb_rd = chi * sec["Wpl"] * fy / GAMMA_M1
    return {"Mcr_kNm": mcr / 1e6, "lambda_lt": lam, "alpha_lt": alpha,
            "chi_lt": chi, "Mb_Rd_kNm": mb_rd / 1e6,
            "It_mm4": tp["It_mm4"], "Iw_mm6": tp["Iw_mm6"], "C1": c1}


def shear_resistance(sec: dict[str, float], fy: float) -> float:
    return shear_area(sec) * (fy / math.sqrt(3)) / GAMMA_M0 / 1e3   # kN


# --------------------------------------------------------------------------- bolts / welds
BOLT_AS = {"M12": 84.3, "M16": 157.0, "M20": 245.0, "M24": 353.0, "M30": 561.0}
BOLT_FUB = {"4.6": 400.0, "5.6": 500.0, "8.8": 800.0, "10.9": 1000.0}
_BETA_W = {"S235": 0.8, "S275": 0.85, "S355": 0.9}


def bolt_shear_resistance(size: str, grade: str, n_bolts: int = 1,
                          shear_planes: int = 1) -> float:
    """Fv,Rd per EN 1993-1-8 Table 3.4 (threads in shear plane), kN total."""
    alpha_v = 0.6 if grade in ("4.6", "5.6", "8.8") else 0.5
    fub = BOLT_FUB[grade]
    a_s = BOLT_AS[size]
    return alpha_v * fub * a_s / GAMMA_M2 / 1e3 * n_bolts * shear_planes


def weld_resistance(a_mm: float, length_mm: float, grade: str = "S355") -> float:
    """Fillet-weld resistance (simplified method, 4.5.3.3), kN."""
    fu = STEEL_GRADES[grade][1]
    fvw_d = fu / (math.sqrt(3) * _BETA_W[grade] * GAMMA_M2)
    return fvw_d * a_mm * length_mm / 1e3


# --------------------------------------------------------------------------- findings
_CL = {
    "class": "EN 1993-1-1 5.5 / Table 5.2",
    "bending": "EN 1993-1-1 6.2.5",
    "shear": "EN 1993-1-1 6.2.6",
    "buckling": "EN 1993-1-1 6.3.1",
    "ltb": "EN 1993-1-1 6.3.2.2",
    "interaction": "EN 1993-1-1 6.2.1 (conservative linear)",
    "bolt": "EN 1993-1-8 Table 3.4",
    "weld": "EN 1993-1-8 4.5.3.3",
}


def _finding(idx: int, rule: str, elem_id: str, elem_type: str, status: str,
             measured, required, unit: str, clause: str, detail: str,
             extra: dict | None = None) -> dict[str, Any]:
    return {
        "finding_id": f"STL-{idx:03d}", "rule_id": rule, "discipline": "steel",
        "element": {"id": elem_id, "type": elem_type}, "status": status,
        "measured_value": measured, "required_value": required, "unit": unit,
        "clause_reference": clause, "calculation": extra or {},
        "explanation": {"answer": f"{detail} Deterministic closed-form check per "
                                  f"{clause} (demonstration factors, not legal code)."},
    }


def _status(util: float) -> str:
    return "fail" if util > 1.0 else "warning" if util > 0.9 else "pass"


def run_steel_checks(design: dict[str, Any]) -> list[dict[str, Any]]:
    """Steel member and connection findings in the standard cited-finding schema."""
    out: list[dict[str, Any]] = []
    idx = 0
    for m in design.get("steel_members", []) or []:
        mid = str(m.get("id", "?"))
        sec_name = str(m.get("section", "")).upper()
        sec = SECTIONS.get(sec_name)
        grade = str(m.get("grade", "S275")).upper()
        fy = STEEL_GRADES.get(grade, STEEL_GRADES["S275"])[0]
        if sec is None:
            idx += 1
            out.append(_finding(idx, "STL-SECTION-UNKNOWN", mid, m.get("type", "member"),
                                "warning", sec_name, "known section", "",
                                _CL["class"], f"Section {sec_name} is not in the "
                                "library; member not verified — treated as missing "
                                "information, not as passing."))
            continue
        acts = m.get("actions", {}) or {}
        cls = classify(sec, fy)
        idx += 1
        out.append(_finding(idx, "STL-SECTION-CLASS", mid, m.get("type", "member"),
                            "pass" if cls <= 2 else "fail", cls, 2, "class",
                            _CL["class"],
                            f"{sec_name} in {grade} is class {cls} in bending"
                            + ("; plastic verification valid." if cls <= 2 else
                               "; plastic properties are NOT valid for this section — "
                               "checks below are unconservative and the member fails "
                               "classification for the plastic method.")))
        med = float(acts.get("Med_kNm", 0) or 0)
        if med:
            mc = bending_resistance(sec, fy)
            u = med / mc
            idx += 1
            out.append(_finding(idx, "STL-BENDING-ULS", mid, m.get("type", "member"),
                                _status(u), round(med, 1), round(mc, 1), "kNm",
                                _CL["bending"],
                                f"Med = {med:.1f} kNm against Mc,Rd = Wpl fy/gM0 = "
                                f"{mc:.1f} kNm (utilisation {u:.2f}).",
                                {"utilisation": round(u, 3)}))
        # Lateral-torsional buckling: unrestrained beams with a stated unbraced
        # length are verified; without a length the panel reports the gap (never
        # a silent pass), and a beam declared restrained needs no LTB check.
        l_ltb = float(m.get("Lcr_mm") or m.get("L_mm") or 0)
        if (med and m.get("type") == "steel_beam"
                and not m.get("laterally_restrained") and l_ltb > 0):
            lt = ltb_resistance(sec, fy, l_ltb)
            u = med / lt["Mb_Rd_kNm"]
            idx += 1
            out.append(_finding(idx, "STL-LTB", mid, "steel_beam",
                                _status(u), round(med, 1),
                                round(lt["Mb_Rd_kNm"], 1), "kNm", _CL["ltb"],
                                f"Unrestrained over {l_ltb / 1e3:.1f} m: "
                                f"Mcr = {lt['Mcr_kNm']:.1f} kNm (C1 = 1.0, uniform"
                                f"-moment lower bound; geometric It/Iw, "
                                f"conservative), lambda_LT = "
                                f"{lt['lambda_lt']:.2f}, chi_LT = "
                                f"{lt['chi_lt']:.3f}, Mb,Rd = "
                                f"{lt['Mb_Rd_kNm']:.1f} kNm against Med = "
                                f"{med:.1f} kNm (utilisation {u:.2f}).",
                                {**{k: round(v, 3) for k, v in lt.items()},
                                 "L_ltb_mm": l_ltb, "utilisation": round(u, 3)}))
        ved = float(acts.get("Ved_kN", 0) or 0)
        if ved:
            vpl = shear_resistance(sec, fy)
            u = ved / vpl
            idx += 1
            out.append(_finding(idx, "STL-SHEAR-ULS", mid, m.get("type", "member"),
                                _status(u), round(ved, 1), round(vpl, 1), "kN",
                                _CL["shear"],
                                f"Ved = {ved:.1f} kN against Vpl,Rd = "
                                f"{vpl:.1f} kN (utilisation {u:.2f}).",
                                {"Av_mm2": round(shear_area(sec), 0),
                                 "utilisation": round(u, 3)}))
        ned = float(acts.get("Ned_kN", 0) or 0)
        if ned:
            lcr = float(m.get("Lcr_mm") or m.get("L_mm") or 0)
            if lcr > 0:
                b = buckling_resistance(sec, fy, lcr, axis="z")
                u = ned / b["Nb_Rd_kN"]
                idx += 1
                out.append(_finding(idx, "STL-COMPRESSION-BUCKLING", mid,
                                    m.get("type", "member"), _status(u),
                                    round(ned, 1), round(b["Nb_Rd_kN"], 1), "kN",
                                    _CL["buckling"],
                                    f"Ned = {ned:.0f} kN against minor-axis flexural "
                                    f"buckling Nb,Rd = {b['Nb_Rd_kN']:.0f} kN "
                                    f"(Ncr = {b['Ncr_kN']:.0f} kN, lambda = "
                                    f"{b['lambda_bar']:.2f}, chi = {b['chi']:.2f}; "
                                    f"utilisation {u:.2f}).",
                                    {**{k: round(v, 3) for k, v in b.items()},
                                     "utilisation": round(u, 3)}))
            if med and lcr > 0:
                b = buckling_resistance(sec, fy, lcr, axis="z")
                u = ned / b["Nb_Rd_kN"] + med / bending_resistance(sec, fy)
                idx += 1
                out.append(_finding(idx, "STL-NM-INTERACTION", mid,
                                    m.get("type", "member"), _status(u),
                                    round(u, 2), 1.0, "-", _CL["interaction"],
                                    f"Conservative linear N+M interaction "
                                    f"utilisation {u:.2f} (<= 1.0 required)."))
    for c in design.get("connections", []) or []:
        cid = str(c.get("id", "?"))
        if c.get("kind") == "bolt_group":
            frd = bolt_shear_resistance(c["size"], c["bolt_grade"],
                                        int(c.get("n", 1)), int(c.get("planes", 1)))
            fed = float(c.get("F_kN", 0) or 0)
            u = fed / frd if frd else float("inf")
            idx += 1
            out.append(_finding(idx, "STL-BOLT-SHEAR", cid, "bolt_group",
                                _status(u), round(fed, 1), round(frd, 1), "kN",
                                _CL["bolt"],
                                f"{c.get('n', 1)} x {c['size']} {c['bolt_grade']} in "
                                f"shear: Fed = {fed:.0f} kN against Fv,Rd = "
                                f"{frd:.1f} kN (utilisation {u:.2f}).",
                                {"n_bolts": int(c.get("n", 1)),
                                 "bolt_size_mm": float(c["size"].lstrip("M")),
                                 "bolt_grade_class": float(c["bolt_grade"]),
                                 "utilisation": round(u, 3)}))
        elif c.get("kind") == "weld":
            frd = weld_resistance(float(c["a_mm"]), float(c["l_mm"]),
                                  str(c.get("grade", "S355")).upper())
            fed = float(c.get("F_kN", 0) or 0)
            u = fed / frd if frd else float("inf")
            idx += 1
            out.append(_finding(idx, "STL-WELD-RESISTANCE", cid, "weld",
                                _status(u), round(fed, 1), round(frd, 1), "kN",
                                _CL["weld"],
                                f"Fillet weld a = {c['a_mm']} mm, l = {c['l_mm']} mm: "
                                f"Fed = {fed:.0f} kN against Fw,Rd = {frd:.1f} kN "
                                f"(utilisation {u:.2f}).",
                                {"a_mm": float(c["a_mm"]), "l_mm": float(c["l_mm"]),
                                 "utilisation": round(u, 3)}))
    return out
