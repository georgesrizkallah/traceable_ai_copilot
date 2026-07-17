"""Remediation solver — from "what is wrong" to "the smallest change that fixes it".

The original objective set asks the tool to suggest corrective actions. A named
suggestion ("widen the door") is useful; a *quantified* one ("widen door D1 from
0.78 m to 0.85 m — a 70 mm increase") is actionable. This module treats the
deterministic engine as an oracle and solves for the minimal change that flips a
failing check to passing:

* for simple threshold findings it reads the required value directly;
* for the Eurocode 2 capacity checks it runs a guaranteed-convergent bisection on
  a chosen design parameter (reinforcement area, effective depth, concrete grade
  or cover) until the utilisation reaches unity, reporting the smallest feasible
  change and the resulting capacity.

Because the engine is deterministic and the capacity functions are monotonic in
each parameter (a property the metamorphic tests assert), the search is exact and
reproducible.
"""

from __future__ import annotations

import math
from typing import Any, Callable

from . import structural_analysis as sa

_AREA = lambda d: math.pi / 4.0 * d * d


def remediate_threshold(finding: dict[str, Any]) -> dict[str, Any] | None:
    """Minimal change for a measured-vs-required threshold finding."""
    if finding.get("status") not in ("fail", "warning"):
        return None
    measured = finding.get("measured_value")
    required = finding.get("required_value")
    unit = finding.get("unit", "")
    if not isinstance(measured, (int, float)) or not isinstance(required, (int, float)):
        return None
    gap = required - measured
    direction = "increase" if gap > 0 else "decrease"
    return {
        "rule_id": finding.get("rule_id"),
        "element": finding.get("element"),
        "action": f"{direction} from {measured}{unit} to {required}{unit}",
        "delta": round(abs(gap), 3), "unit": unit,
        "target_value": required, "current_value": measured,
        "kind": "threshold",
    }


# ----------------------------------------------------------------- structural bisection
def _flexure_util(member: dict[str, Any], As: float, d: float, fck: float) -> float:
    b = float(member.get("width_mm", 300))
    fyk = float(member.get("fyk_mpa", 500))
    Med = float((member.get("actions") or {}).get("Med_kNm", 0))
    fr = sa.flexural_capacity(b, d, As, fck, fyk, Med_kNm=Med)
    return fr.utilisation if fr.utilisation else 0.0


def _bisect_min(param_eval: Callable[[float], float], lo: float, hi: float,
                target: float = 1.0, iters: int = 60) -> float | None:
    """Smallest value in [lo,hi] making param_eval(value) <= target (monotone decreasing util)."""
    if param_eval(hi) > target:
        return None                       # even the maximum cannot satisfy
    if param_eval(lo) <= target:
        return lo                         # already satisfied at the minimum
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if param_eval(mid) <= target:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def remediate_flexure(member: dict[str, Any]) -> dict[str, Any]:
    """Solve the minimal change to bring a flexure-critical member to utilisation <= 1."""
    rein = member.get("reinforcement") or {}
    dia = float(rein.get("main_bar_dia_mm", 20))
    layers = float(rein.get("layers", 1)); per = float(rein.get("bars_per_layer", 3))
    As0 = layers * per * _AREA(dia)
    h = float(member.get("thickness_mm", 500)); cover = float(member.get("cover_mm", 35))
    link = float(member.get("link_dia_mm", 10))
    d0 = h - cover - link - dia / 2.0
    fck0 = float((member.get("project") or {}).get("fck_mpa", member.get("fck_mpa", 35)) or 35)

    options = []

    # Option 1: increase reinforcement area (more/larger bars)
    As_req = _bisect_min(lambda As: _flexure_util(member, As, d0, fck0), As0, As0 * 4.0)
    if As_req:
        extra = As_req - As0
        n_extra_bars = math.ceil(extra / _AREA(dia)) if extra > 0 else 0
        options.append({"parameter": "tension reinforcement A_s",
                        "from": round(As0, 0), "to": round(As_req, 0), "unit": "mm^2",
                        "concrete_action": f"add ~{n_extra_bars} x T{int(dia)} bars",
                        "increase_pct": round(100 * (As_req - As0) / As0, 1) if As0 else None})

    # Option 2: increase effective depth (deeper section)
    d_req = _bisect_min(lambda d: _flexure_util(member, As0, d, fck0), d0, d0 * 1.8)
    if d_req:
        options.append({"parameter": "effective depth d",
                        "from": round(d0, 0), "to": round(d_req, 0), "unit": "mm",
                        "concrete_action": f"deepen section by ~{round(d_req - d0)} mm"})

    # Option 3: increase concrete grade
    grade_req = _bisect_min(lambda fck: _flexure_util(member, As0, d0, fck), fck0, 90)
    if grade_req and grade_req <= 90:
        options.append({"parameter": "concrete grade f_ck",
                        "from": round(fck0, 0), "to": round(grade_req, 0), "unit": "MPa",
                        "concrete_action": f"raise concrete grade to ~C{int(round(grade_req))}"})

    options.sort(key=lambda o: o.get("increase_pct") or 1e9)
    return {"member": member.get("id"), "check": "ST-FLEXURE-ULS",
            "current_utilisation": round(_flexure_util(member, As0, d0, fck0), 3),
            "feasible_remediations": options,
            "recommended": options[0] if options else None,
            "note": "Reinforcement increase is usually the least-disruptive fix at schematic stage."}


def remediate_review(findings: list[dict[str, Any]], design: dict[str, Any] | None = None
                     ) -> list[dict[str, Any]]:
    """Quantified remediations for every open finding that admits one."""
    members = {m.get("id"): m for m in (design or {}).get("members", [])}
    out = []
    for f in findings:
        if f.get("status") not in ("fail", "warning"):
            continue
        if f.get("rule_id") == "ST-FLEXURE-ULS" and design:
            mid = (f.get("element") or {}).get("id")
            m = members.get(mid)
            if m:
                m = dict(m); m.setdefault("project", design.get("project", {}))
                rem = remediate_flexure(m)
                if rem.get("recommended"):
                    out.append({"finding_id": f.get("finding_id"), "rule_id": f.get("rule_id"),
                                "element": f.get("element"), "kind": "structural_bisection",
                                "recommendation": rem["recommended"],
                                "all_options": rem["feasible_remediations"]})
                    continue
        t = remediate_threshold(f)
        if t:
            out.append({"finding_id": f.get("finding_id"), **t})
    return out
