"""Geotechnical capacity checks for shallow foundations (demonstration, EC7-based).

Implements the classical closed-form checks an engineer performs for a pad
footing at concept stage, following the general bearing-capacity formulation of
EN 1997-1 (Eurocode 7) Annex D, which descends from Terzaghi (1943) and the
factor set of Reissner/Prandtl/Vesic:

* **Bearing resistance** (drained):
    ``q_ult = c'·Nc·sc + q'·Nq·sq + 0.5·γ'·B'·Nγ·sγ``
  with ``Nq = e^{π·tanφ'}·tan²(45°+φ'/2)``, ``Nc = (Nq−1)·cotφ'``,
  ``Nγ = 2·(Nq−1)·tanφ'`` and the EC7 Annex D shape factors.
  Verified against the standard tabulated values (φ'=30° → Nq=18.40,
  Nc=30.14, Nγ=20.09).

* **Sliding resistance** (drained): ``H_Rd = V'd·tan(δ)/γ_Rh`` with δ taken as
  the interface friction angle (cast-in-place: δ = φ'crit ≈ φ').

* **Settlement** (immediate/elastic, flexible footing on elastic half-space):
    ``s = q_net·B·(1−ν²)·I_f / E``
  with I_f a shape influence factor, checked against a serviceability limit.

All partial factors and limits are demonstration values carried in
``data/geotech_rules.json`` and tagged not-legal-code; the mechanics are the
real closed forms so every number is reproducible by hand.
"""
from __future__ import annotations

import math
from typing import Any

DEG = math.pi / 180.0

# demonstration partial factors (EC7 DA2-style resistance factors; illustrative)
GAMMA_RV = 1.4          # bearing resistance
GAMMA_RH = 1.1          # sliding resistance
SETTLEMENT_LIMIT_MM = 25.0

# elastic influence factor for a flexible rectangular footing (centre), by L/B
_IF_TABLE = [(1.0, 1.12), (1.5, 1.36), (2.0, 1.53), (3.0, 1.78),
             (5.0, 2.10), (10.0, 2.54)]


# ---------------------------------------------------------------- factors
def bearing_factors(phi_deg: float) -> dict[str, float]:
    """EC7 Annex D bearing-capacity factors for drained conditions."""
    phi = phi_deg * DEG
    if phi_deg <= 0.0:
        # undrained/φ=0 analytic limits: Nq=1, Nc=π+2 (=5.14), Nγ=0
        return {"Nq": 1.0, "Nc": math.pi + 2.0, "Ngamma": 0.0}
    nq = math.exp(math.pi * math.tan(phi)) * math.tan(math.pi / 4 + phi / 2) ** 2
    nc = (nq - 1.0) / math.tan(phi)
    ng = 2.0 * (nq - 1.0) * math.tan(phi)
    return {"Nq": nq, "Nc": nc, "Ngamma": ng}


def shape_factors(phi_deg: float, B: float, L: float) -> dict[str, float]:
    """EC7 Annex D shape factors for a rectangle B×L (B ≤ L), drained."""
    r = min(B, L) / max(B, L)
    phi = phi_deg * DEG
    sq = 1.0 + r * math.sin(phi)
    sg = 1.0 - 0.3 * r
    nq = bearing_factors(phi_deg)["Nq"]
    sc = (sq * nq - 1.0) / (nq - 1.0) if nq > 1.0 else 1.0
    return {"sq": sq, "sc": sc, "sgamma": sg}


def influence_factor(B: float, L: float) -> float:
    ratio = max(B, L) / min(B, L)
    prev = _IF_TABLE[0]
    for pt in _IF_TABLE[1:]:
        if ratio <= pt[0]:
            # linear interpolation
            f = (ratio - prev[0]) / (pt[0] - prev[0])
            return prev[1] + f * (pt[1] - prev[1])
        prev = pt
    return _IF_TABLE[-1][1]


# ---------------------------------------------------------------- checks
def check_bearing(f: dict[str, Any]) -> dict[str, Any]:
    soil = f.get("soil", {})
    phi = float(soil.get("phi_deg", 0.0))
    c = float(soil.get("c_kPa", 0.0))
    gamma = float(soil.get("gamma_kN_m3", 18.0))
    B = float(f["B_m"]); L = float(f.get("L_m", B)); D = float(f.get("depth_m", 0.0))
    V = float(f.get("V_kN", 0.0))

    n = bearing_factors(phi)
    s = shape_factors(phi, B, L)
    q_over = gamma * D                                   # overburden at founding level
    q_ult = (c * n["Nc"] * s["sc"]
             + q_over * n["Nq"] * s["sq"]
             + 0.5 * gamma * B * n["Ngamma"] * s["sgamma"])
    q_rd = q_ult / GAMMA_RV
    q_ed = V / (B * L) if B * L > 0 else float("inf")
    util = q_ed / q_rd if q_rd > 0 else float("inf")
    return {
        "check": "bearing", "q_ed_kpa": round(q_ed, 1), "q_ult_kpa": round(q_ult, 1),
        "q_rd_kpa": round(q_rd, 1), "utilisation": round(util, 3),
        "factors": {k: round(v, 2) for k, v in {**n, **s}.items()},
        "ok": util <= 1.0,
    }


def check_sliding(f: dict[str, Any]) -> dict[str, Any] | None:
    H = float(f.get("H_kN", 0.0))
    if H <= 0.0:
        return None
    soil = f.get("soil", {})
    phi = float(soil.get("phi_deg", 0.0))
    V = float(f.get("V_kN", 0.0))
    h_rd = V * math.tan(phi * DEG) / GAMMA_RH
    util = H / h_rd if h_rd > 0 else float("inf")
    return {"check": "sliding", "h_ed_kn": round(H, 1), "h_rd_kn": round(h_rd, 1),
            "utilisation": round(util, 3), "ok": util <= 1.0}


def check_settlement(f: dict[str, Any]) -> dict[str, Any] | None:
    soil = f.get("soil", {})
    E = float(soil.get("E_mpa", 0.0))
    if E <= 0.0:
        return None
    nu = float(soil.get("nu", 0.3))
    B = float(f["B_m"]); L = float(f.get("L_m", B)); D = float(f.get("depth_m", 0.0))
    gamma = float(soil.get("gamma_kN_m3", 18.0))
    V = float(f.get("V_kN", 0.0))
    q_net = V / (B * L) - gamma * D                       # net increase at founding level
    q_net = max(q_net, 0.0)
    i_f = influence_factor(B, L)
    s_mm = q_net * B * (1 - nu ** 2) * i_f / (E * 1000.0) * 1000.0  # kPa·m/MPa → mm
    util = s_mm / SETTLEMENT_LIMIT_MM
    return {"check": "settlement", "settlement_mm": round(s_mm, 1),
            "limit_mm": SETTLEMENT_LIMIT_MM, "utilisation": round(util, 3),
            "influence_factor": round(i_f, 2), "ok": s_mm <= SETTLEMENT_LIMIT_MM}


# ---------------------------------------------------------------- findings
_CLAUSES = {
    "bearing": "EN 1997-1 6.5.2 / Annex D",
    "sliding": "EN 1997-1 6.5.3",
    "settlement": "EN 1997-1 6.6.2",
}


def run_geotech_checks(design: dict[str, Any]) -> list[dict[str, Any]]:
    """Run bearing / sliding / settlement on every ``foundations`` entry and emit
    findings in the standard cited-finding schema."""
    findings: list[dict[str, Any]] = []
    idx = 0
    for f in design.get("foundations", []) or []:
        fid = str(f.get("id", f"F{idx + 1}"))
        results = [check_bearing(f)]
        sl = check_sliding(f)
        if sl:
            results.append(sl)
        st = check_settlement(f)
        if st:
            results.append(st)
        for r in results:
            idx += 1
            status = "pass" if r["ok"] else "fail"
            if r["ok"] and r["utilisation"] > 0.9:
                status = "warning"
            name = r.pop("check")
            measured = {"bearing": r.get("q_ed_kpa"),
                        "sliding": r.get("h_ed_kn"),
                        "settlement": r.get("settlement_mm")}[name]
            required = {"bearing": r.get("q_rd_kpa"),
                        "sliding": r.get("h_rd_kn"),
                        "settlement": r.get("limit_mm")}[name]
            unit = {"bearing": "kPa", "sliding": "kN", "settlement": "mm"}[name]
            findings.append({
                "finding_id": f"GEO-{idx:03d}",
                "rule_id": f"GEO-{name.upper()}",
                "discipline": "geotechnical",
                "element": {"id": fid, "type": "footing"},
                "status": status,
                "measured_value": measured,
                "required_value": required,
                "unit": unit,
                "clause_reference": _CLAUSES[name],
                "calculation": r,
                "explanation": {
                    "answer": (f"Footing {fid}: {name} check — measured {measured} {unit} "
                               f"against required {required} {unit} "
                               f"(utilisation {r['utilisation']}). "
                               f"Deterministic closed-form check per {_CLAUSES[name]} "
                               f"(demonstration factors, not legal code)."),
                },
            })
    return findings
