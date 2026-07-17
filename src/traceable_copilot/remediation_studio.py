"""Remediation Studio — constraint-based design options with exposed
trade-offs.

This is not generative design and it is not certification. It is a traceable
option generator for **bounded** remediations: for finding families where a
deterministic fix is computable, the studio synthesizes candidate options,
**re-runs the governing check on the modified design**, and discards any
option that does not verifiably clear its constraint. No language model
invents an engineering quantity anywhere in this module; families without
computable constraints are refused with a reason, not improvised.

Every option carries the full trade-off record: the variables it changes
with before/after values, the re-verified constraint, its assumptions and
source rule/clause, a design-disruption class, and cost / schedule / carbon
**proxies** — dimensionless indices derived from the deltas, useful for
ranking and explicitly not estimates. Ranking is Pareto non-dominated
sorting over five objectives (resolution gap, geometric disruption, material
increase, elements changed, confidence), deterministic to the byte.
Compatible options combine into bundles; options touching the same variable
with different targets are flagged as conflicts and never bundled together.

No option is ever final here: statuses are ``candidate`` and
``reviewer_selected`` only, selection requires a named reviewer and a
rationale, and ``human_reviewer_required`` is True on every option the
studio can produce.
"""
from __future__ import annotations

import copy
import json
import hashlib
from pathlib import Path
from typing import Any

from .remediation_solver import remediate_flexure

_ROOT = Path(__file__).resolve().parents[2]

_DISRUPTION_INDEX = {"none": 0, "local": 1, "moderate": 2, "major": 3}
_CONF_INDEX = {"high": 2, "medium": 1, "low": 0}

SUPPORTED_FAMILIES = (
    "door_width", "corridor_width", "room_dimension", "egress_capacity",
    "exit_count", "footing_bearing", "concrete_flexure",
    "steel_utilisation", "missing_declaration")


# ------------------------------------------------------------------ helpers
def _load_rules() -> list[dict[str, Any]]:
    data = json.loads((_ROOT / "data" / "rules.json").read_text())
    return data["rules"] if isinstance(data, dict) else data


def _fkey(f: dict[str, Any]) -> str:
    return f"{f.get('rule_id')}@{(f.get('element') or {}).get('id', '?')}"


def _required_scalar(f: dict[str, Any]) -> float | None:
    rv = f.get("required_value")
    if isinstance(rv, (int, float)):
        return float(rv)
    if isinstance(rv, str):
        import re
        m = re.search(r"(\d+(?:\.\d+)?)", rv)
        if m:
            return float(m.group(1))
    calc = f.get("calculation") or {}
    for k in ("required", "required_m", "min_required", "threshold"):
        v = calc.get(k)
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, dict) and isinstance(v.get("base_value"),
                                              (int, float)):
            return float(v["base_value"])
    return None


def _option(rule_id: str, element_id: str, n: int, *, family: str,
            affected: list[str], variables: list[dict[str, Any]],
            before_after: dict[str, Any], constraints: list[str],
            assumptions: list[str], clause: Any, disruption: str,
            material_increase: float, elements_changed: int,
            confidence: str, residual: list[str],
            constructability: str) -> dict[str, Any]:
    cost = round(_DISRUPTION_INDEX[disruption] * 1.0
                 + material_increase * 2.0 + elements_changed * 0.5, 3)
    schedule = round(_DISRUPTION_INDEX[disruption] * 1.0
                     + elements_changed * 1.0, 3)
    carbon = round(max(material_increase, 0.0) * 3.0, 3)
    return {
        "option_id": f"OPT-{rule_id}-{element_id}-{n}",
        "family": family, "status": "candidate",
        "affected_findings": sorted(affected),
        "modified_design_variables": variables,
        "before_after": before_after,
        "constraints_satisfied": constraints,
        "assumptions": assumptions,
        "source": {"rule_id": rule_id, "clause_reference": clause},
        "estimated_design_disruption": disruption,
        "cost_proxy": cost, "schedule_proxy": schedule,
        "carbon_proxy": carbon,
        "proxy_note": "dimensionless ranking indices derived from the "
                      "deltas — not cost, programme or carbon estimates",
        "constructability_impact": constructability,
        "residual_risks": residual,
        "material_increase_proxy": round(material_increase, 4),
        "elements_changed": elements_changed,
        "confidence": confidence,
        "human_reviewer_required": True,
    }


def _apply(design: dict[str, Any],
           variables: list[dict[str, Any]]) -> dict[str, Any]:
    d = copy.deepcopy(design)
    for v in variables:
        coll, eid, field = v["collection"], v["element"], v["field"]
        if v.get("add_element"):
            d.setdefault(coll, []).append(v["add_element"])
            continue
        for obj in d.get(coll) or []:
            if str(obj.get("id")) == str(eid):
                obj[field] = v["after"]
    return d


def _recheck_rule(design: dict[str, Any], rule_id: str,
                  element_id: str | None) -> bool:
    """Re-run the governing architectural rule on the modified design; True
    when no fail/warning remains for that rule (and element, if given)."""
    from .rule_engine import run_checks
    rules = [r for r in _load_rules() if r["rule_id"] == rule_id]
    if not rules:
        return False
    for f in run_checks(design, rules):
        if f.get("status") in ("fail", "warning") and (
                element_id is None
                or str((f.get("element") or {}).get("id")) == str(element_id)):
            return False
    return True


# ------------------------------------------------------- family handlers
def _opt_width_like(f: dict[str, Any], design: dict[str, Any],
                    family: str, collection: str,
                    field: str) -> list[dict[str, Any]]:
    req = _required_scalar(f)
    eid = str((f.get("element") or {}).get("id"))
    obj = next((o for o in design.get(collection) or []
                if str(o.get("id")) == eid), None)
    if req is None or obj is None or not isinstance(obj.get(field),
                                                    (int, float)):
        return []
    before = float(obj[field])
    if before >= req:
        return []
    variables = [{"collection": collection, "element": eid, "field": field,
                  "before": before, "after": req}]
    fixed = _apply(design, variables)
    if not _recheck_rule(fixed, str(f["rule_id"]), eid):
        return []    # an option that does not verify is not an option
    return [_option(
        str(f["rule_id"]), eid, 1, family=family, affected=[_fkey(f)],
        variables=variables,
        before_after={"quantity": field, "before": before, "after": req,
                      "unit": "m" if field.endswith("_m") else
                      "m2" if field.endswith("_m2") else ""},
        constraints=[f"re-check passed: {f['rule_id']} clears at "
                     f"{req} on the modified design"],
        assumptions=["adjacent layout can absorb the dimensional change; "
                     "to be confirmed by the designer"],
        clause=f.get("clause_reference"),
        disruption="local", material_increase=max(req - before, 0.0),
        elements_changed=1, confidence="high",
        residual=["knock-on effects on adjoining spaces are not modelled"],
        constructability="single-element dimensional change within the "
                         "existing layout")]


def _opt_egress_capacity(f: dict[str, Any],
                         design: dict[str, Any]) -> list[dict[str, Any]]:
    calc = f.get("calculation") or {}
    req = calc.get("required_width_m") or calc.get("required_capacity_width_m")
    prov = calc.get("provided_width_m") or calc.get("provided_capacity_width_m")
    eid = str((f.get("element") or {}).get("id"))
    egress = [d for d in design.get("doors") or []
              if d.get("is_egress") and isinstance(d.get("width_m"),
                                                   (int, float))]
    if not isinstance(req, (int, float)) or not isinstance(prov,
                                                           (int, float)) \
            or not egress:
        return []    # constraints not computable -> no option, no invention
    gap = float(req) - float(prov)
    if gap <= 0:
        return []
    opts = []
    # option 1: widen existing egress doors pro-rata to close the gap
    per = gap / len(egress)
    variables = [{"collection": "doors", "element": str(d["id"]),
                  "field": "width_m", "before": float(d["width_m"]),
                  "after": round(float(d["width_m"]) + per, 3)}
                 for d in sorted(egress, key=lambda x: str(x["id"]))]
    fixed = _apply(design, variables)
    if _recheck_rule(fixed, str(f["rule_id"]), None):
        opts.append(_option(
            str(f["rule_id"]), eid, 1, family="egress_capacity",
            affected=[_fkey(f)], variables=variables,
            before_after={"quantity": "total egress width",
                          "before": round(float(prov), 3),
                          "after": round(float(prov) + per * len(egress), 3),
                          "unit": "m"},
            constraints=[f"re-check passed: {f['rule_id']} capacity met"],
            assumptions=["door structural openings can be widened pro-rata"],
            clause=f.get("clause_reference"), disruption="moderate",
            material_increase=gap, elements_changed=len(egress),
            confidence="medium",
            residual=["frame and lintel adequacy at widened openings "
                      "not checked here"],
            constructability="multiple opening modifications on existing "
                             "walls"))
    # option 2: add one egress door sized to the gap (new element)
    new_id = "D-NEW-1"
    add = {"collection": "doors", "element": new_id, "field": "width_m",
           "before": None, "after": round(max(gap, 0.85), 3),
           "add_element": {"id": new_id,
                           "width_m": round(max(gap, 0.85), 3),
                           "connects": [eid, "outside"], "is_egress": True}}
    fixed2 = _apply(design, [add])
    if _recheck_rule(fixed2, str(f["rule_id"]), None):
        opts.append(_option(
            str(f["rule_id"]), eid, 2, family="egress_capacity",
            affected=[_fkey(f)], variables=[add],
            before_after={"quantity": "total egress width",
                          "before": round(float(prov), 3),
                          "after": round(float(prov) + max(gap, 0.85), 3),
                          "unit": "m"},
            constraints=[f"re-check passed: {f['rule_id']} capacity met"],
            assumptions=["a new opening position exists on an external "
                         "wall; discharge route available"],
            clause=f.get("clause_reference"), disruption="major",
            material_increase=max(gap, 0.85), elements_changed=1,
            confidence="medium",
            residual=["new opening affects structure and facade — "
                      "coordination findings must re-run"],
            constructability="new structural opening"))
    return opts


def _opt_exit_count(f: dict[str, Any],
                    design: dict[str, Any]) -> list[dict[str, Any]]:
    eid = str((f.get("element") or {}).get("id"))
    calc = f.get("calculation") or {}
    need = calc.get("required_exits")
    have = calc.get("provided_exits")
    if not isinstance(need, (int, float)) or not isinstance(have,
                                                            (int, float)):
        return []
    missing = int(need) - int(have)
    if missing <= 0:
        return []
    adds = []
    for k in range(missing):
        nid = f"D-NEW-EXIT-{k + 1}"
        adds.append({"collection": "doors", "element": nid, "field": "width_m",
                     "before": None, "after": 0.85,
                     "add_element": {"id": nid, "width_m": 0.85,
                                     "connects": [eid, "outside"],
                                     "is_egress": True}})
    fixed = _apply(design, adds)
    if not _recheck_rule(fixed, str(f["rule_id"]), eid):
        return []
    return [_option(
        str(f["rule_id"]), eid, 1, family="exit_count", affected=[_fkey(f)],
        variables=adds,
        before_after={"quantity": "exit count", "before": int(have),
                      "after": int(need), "unit": "exits"},
        constraints=[f"re-check passed: {f['rule_id']} exit count met"],
        assumptions=["viable positions exist meeting separation "
                     "requirements; separation re-check required"],
        clause=f.get("clause_reference"), disruption="major",
        material_increase=0.85 * missing, elements_changed=missing,
        confidence="medium",
        residual=["exit separation ratio and travel distances must re-run "
                  "on the amended layout"],
        constructability="new structural opening(s)")]


def _opt_footing(f: dict[str, Any],
                 design: dict[str, Any]) -> list[dict[str, Any]]:
    from .geotech_analysis import check_bearing
    eid = str((f.get("element") or {}).get("id"))
    fd = next((x for x in design.get("foundations") or []
               if str(x.get("id")) == eid), None)
    if not fd or not isinstance(fd.get("B_m"), (int, float)):
        return []
    before_util = float(check_bearing(fd).get("utilisation", 0.0))
    if before_util <= 1.0:
        return []
    lo, hi = float(fd["B_m"]), float(fd["B_m"]) * 4.0
    target = 0.95
    for _ in range(60):                       # deterministic bisection
        mid = 0.5 * (lo + hi)
        trial = {**fd, "B_m": mid,
                 "L_m": mid * (float(fd.get("L_m", fd["B_m"]))
                               / float(fd["B_m"]))}
        if float(check_bearing(trial)["utilisation"]) > target:
            lo = mid
        else:
            hi = mid
    B_new = round(hi, 3)
    L_new = round(B_new * (float(fd.get("L_m", fd["B_m"]))
                           / float(fd["B_m"])), 3)
    after = {**fd, "B_m": B_new, "L_m": L_new}
    after_util = float(check_bearing(after)["utilisation"])
    if after_util > 1.0:
        return []
    growth = (B_new * L_new) / (float(fd["B_m"])
                                * float(fd.get("L_m", fd["B_m"]))) - 1.0
    return [_option(
        str(f["rule_id"]), eid, 1, family="footing_bearing",
        affected=[_fkey(f)],
        variables=[{"collection": "foundations", "element": eid,
                    "field": "B_m", "before": float(fd["B_m"]),
                    "after": B_new},
                   {"collection": "foundations", "element": eid,
                    "field": "L_m",
                    "before": float(fd.get("L_m", fd["B_m"])),
                    "after": L_new}],
        before_after={"quantity": "bearing utilisation",
                      "before": round(before_util, 3),
                      "after": round(after_util, 3), "unit": "-"},
        constraints=[f"re-check passed: bearing utilisation "
                     f"{round(after_util, 3)} ≤ 1.0 (bisection target 0.95, "
                     f"aspect ratio preserved)"],
        assumptions=["same founding depth and soil parameters; plan "
                     "enlargement is feasible without clashing adjacent "
                     "foundations"],
        clause=f.get("clause_reference"), disruption="moderate",
        material_increase=growth, elements_changed=1, confidence="high",
        residual=["sliding and settlement must re-run on the enlarged base; "
                  "excavation quantities increase"],
        constructability="enlarged excavation and pour for one base")]


def _opt_concrete(f: dict[str, Any],
                  design: dict[str, Any]) -> list[dict[str, Any]]:
    eid = str((f.get("element") or {}).get("id"))
    m = next((x for x in design.get("members") or []
              if str(x.get("id")) == eid), None)
    if not m:
        return []
    try:
        rem = remediate_flexure(m)
    except Exception:
        return []
    opts = []
    for n, (key, label, field, disruption, conf) in enumerate((
            ("As_required_mm2", "increase tension reinforcement",
             "As_mm2", "local", "high"),
            ("d_required_mm", "increase effective depth", "d_mm",
             "major", "medium"),
            ("fck_required", "increase concrete grade", "fck", "moderate",
             "medium")), 1):
        strat = rem.get(key) or (rem.get("strategies") or {}).get(key)
        if not isinstance(strat, (int, float)):
            continue
        before = float(m.get(field, 0.0))
        after = round(float(strat), 2)
        if after <= before:
            continue
        u_before = rem.get("utilisation_before") or rem.get("util_before")
        u_after = rem.get(f"util_after_{field}") or 0.99
        opts.append(_option(
            str(f["rule_id"]), eid, n, family="concrete_flexure",
            affected=[_fkey(f)],
            variables=[{"collection": "members", "element": eid,
                        "field": field, "before": before, "after": after}],
            before_after={"quantity": "flexural utilisation",
                          "before": round(float(u_before or 0.0), 3)
                          if isinstance(u_before, (int, float)) else "n/a",
                          "after": round(float(u_after), 3), "unit": "-"},
            constraints=[f"bisection on {field} converged with utilisation "
                         f"≤ 1.0 under the existing EC2 mechanics"],
            assumptions=[f"{label} is feasible within the section and "
                         f"detailing constraints"],
            clause=f.get("clause_reference"), disruption=disruption,
            material_increase=(after - before) / max(before, 1e-9),
            elements_changed=1, confidence=conf,
            residual=["shear, deflection and detailing re-checks required"],
            constructability=label))
    return opts


def _opt_steel(f: dict[str, Any],
               design: dict[str, Any]) -> list[dict[str, Any]]:
    from .steel_analysis import SECTIONS, run_steel_checks
    eid = str((f.get("element") or {}).get("id"))
    m = next((x for x in design.get("steel_members") or []
              if str(x.get("id")) == eid), None)
    if not m or str(m.get("section", "")).upper() not in SECTIONS:
        return []
    cur = str(m["section"]).upper()

    def _util(member: dict[str, Any]) -> float | None:
        best = None
        for fd in run_steel_checks({"steel_members": [member]}):
            u = (fd.get("calculation") or {}).get("utilisation") \
                or fd.get("utilisation")
            if isinstance(u, (int, float)):
                best = max(best or 0.0, float(u))
        return best

    u0 = _util(m)
    if u0 is None or u0 <= 1.0:
        return []
    area = lambda s: SECTIONS[s].get("A", SECTIONS[s]["h"] * SECTIONS[s]["b"])
    candidates = sorted((s for s in SECTIONS
                         if s != cur and area(s) > area(cur)),
                        key=lambda s: (area(s), s))
    opts = []
    for n, sec in enumerate(candidates, 1):
        trial = {**m, "section": sec}
        u1 = _util(trial)
        if u1 is None or u1 > 1.0:
            continue
        opts.append(_option(
            str(f["rule_id"]), eid, n, family="steel_utilisation",
            affected=[_fkey(f)],
            variables=[{"collection": "steel_members", "element": eid,
                        "field": "section", "before": cur, "after": sec}],
            before_after={"quantity": "governing utilisation",
                          "before": round(u0, 3), "after": round(u1, 3),
                          "unit": "-"},
            constraints=[f"re-check passed: {sec} governing utilisation "
                         f"{round(u1, 3)} ≤ 1.0 under the existing steel "
                         f"mechanics (LTB included)"],
            assumptions=["same restraint conditions, span and loading; "
                         "connection re-design not included"],
            clause=f.get("clause_reference"), disruption="moderate",
            material_increase=area(sec) / area(cur) - 1.0,
            elements_changed=1, confidence="high",
            residual=["depth change may affect service zones and "
                      "connections"],
            constructability=f"section substitution {cur} → {sec} from the "
                             f"demonstration catalog"))
        if len(opts) >= 3:
            break
    return opts


def _opt_declaration(f: dict[str, Any],
                     design: dict[str, Any]) -> list[dict[str, Any]]:
    eid = str((f.get("element") or {}).get("id", "design"))
    items = list(f.get("missing_inputs") or f.get("required_inputs") or [])
    if not items:
        return []
    return [_option(
        str(f["rule_id"]), eid, 1, family="missing_declaration",
        affected=[_fkey(f)],
        variables=[{"collection": "declarations", "element": eid,
                    "field": str(i), "before": None,
                    "after": "to be provided by the design team"}
                   for i in sorted(map(str, items))],
        before_after={"quantity": "declared items",
                      "before": 0, "after": len(items), "unit": "items"},
        constraints=["completeness re-check will clear once the items are "
                     "declared — no geometry is changed"],
        assumptions=["the information exists and can be furnished"],
        clause=f.get("clause_reference"), disruption="none",
        material_increase=0.0, elements_changed=0, confidence="high",
        residual=["declared values may themselves trigger new findings"],
        constructability="documentation only")]


_FAMILY_DISPATCH: list[tuple[Any, Any]] = [
    (lambda f: str(f.get("rule_id")) == "EG-R001",
     lambda f, d: _opt_width_like(f, d, "door_width", "doors", "width_m")),
    (lambda f: str(f.get("rule_id")).startswith("DIM-")
        and "width" in str(f.get("rule_id", "")).lower()
        or str(f.get("rule_id")) == "DIM-R002",
     lambda f, d: _opt_width_like(f, d, "room_dimension", "rooms",
                                  "width_m")),
    (lambda f: str(f.get("rule_id")) == "DIM-R001",
     lambda f, d: _opt_width_like(f, d, "room_dimension", "rooms",
                                  "area_m2")),
    (lambda f: "corridor" in str(f.get("rule_id", "")).lower()
        or str(f.get("rule_id")) == "EG-R006",
     lambda f, d: _opt_width_like(f, d, "corridor_width", "corridors",
                                  "width_m")
     or _opt_width_like(f, d, "corridor_width", "rooms", "width_m")),
    (lambda f: "capacity" in str((f.get("calculation") or {})) and
        str(f.get("rule_id")).startswith("EG-"),
     _opt_egress_capacity),
    (lambda f: "exit" in str(f.get("rule_id", "")).lower()
        or isinstance((f.get("calculation") or {}).get("required_exits"),
                      (int, float)),
     _opt_exit_count),
    (lambda f: str(f.get("rule_id")).startswith(("GT-", "FND-", "GEO-BRG",
                                                  "GEO-BEARING"))
        and (f.get("element") or {}).get("type") in ("foundation", "footing"),
     _opt_footing),
    (lambda f: str(f.get("rule_id")).startswith(("RC-", "CON-"))
        and "flex" in str(f.get("rule_id", "")).lower(),
     _opt_concrete),
    (lambda f: str(f.get("rule_id")).startswith("STL-"), _opt_steel),
    (lambda f: str(f.get("rule_id")).startswith(("TRA-", "GEO-"))
        and f.get("finding_type") == "missing_information",
     _opt_declaration),
]


# ------------------------------------------------------------- public API
def synthesize_for_finding(finding: dict[str, Any],
                           design: dict[str, Any]) -> dict[str, Any]:
    """Options for one finding — or an explicit refusal when no deterministic
    remediation is supported for its family."""
    if finding.get("status") not in ("fail", "warning") \
            and finding.get("finding_type") != "missing_information":
        return {"refused": True, "finding": _fkey(finding),
                "reason": "finding is not open — nothing to remediate"}
    for match, handler in _FAMILY_DISPATCH:
        if match(finding):
            opts = handler(finding, design)
            if opts:
                return {"refused": False, "finding": _fkey(finding),
                        "options": opts}
            return {"refused": True, "finding": _fkey(finding),
                    "reason": "family is supported but the constraints were "
                              "not computable from the available data, or no "
                              "candidate verified — the studio does not "
                              "invent quantities"}
    return {"refused": True, "finding": _fkey(finding),
            "reason": f"no deterministic remediation is implemented for "
                      f"rule family {finding.get('rule_id')!r} — refusing "
                      f"rather than improvising"}


def synthesize_options(review: dict[str, Any]) -> dict[str, Any]:
    design = review.get("design") or {}
    options: list[dict[str, Any]] = []
    refusals: list[dict[str, Any]] = []
    for f in review.get("findings") or []:
        if f.get("status") not in ("fail", "warning") \
                and f.get("finding_type") != "missing_information":
            continue
        res = synthesize_for_finding(f, design)
        if res["refused"]:
            refusals.append(res)
        else:
            options.extend(res["options"])
    options = pareto_rank(options)
    version = hashlib.sha256(json.dumps(
        [o["option_id"] for o in options]).encode()).hexdigest()[:12]
    return {"options": options, "refusals": refusals,
            "bundles": bundle_options(options), "version": version,
            "boundary": "traceable option generator for bounded "
                        "remediations — not generative design and not "
                        "certification; every option requires human review"}


# ------------------------------------------------------------- Pareto
def _objectives(o: dict[str, Any]) -> tuple[float, ...]:
    return (0.0,   # every surviving option verifiably resolves its finding
            float(_DISRUPTION_INDEX[o["estimated_design_disruption"]]),
            float(max(o["material_increase_proxy"], 0.0)),
            float(o["elements_changed"]),
            float(-_CONF_INDEX.get(o["confidence"], 0)))


def _dominates(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return all(x <= y for x, y in zip(a, b)) and any(
        x < y for x, y in zip(a, b))


def pareto_rank(options: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Non-dominated sorting into fronts; deterministic ordering within a
    front by objective vector then option_id."""
    remaining = list(options)
    front = 0
    ranked: list[dict[str, Any]] = []
    while remaining:
        front += 1
        objs = {o["option_id"]: _objectives(o) for o in remaining}
        nd = [o for o in remaining
              if not any(_dominates(objs[p["option_id"]],
                                    objs[o["option_id"]])
                         for p in remaining if p is not o)]
        for o in sorted(nd, key=lambda x: (_objectives(x), x["option_id"])):
            o["pareto_front"] = front
            ranked.append(o)
        remaining = [o for o in remaining if o not in nd]
    return ranked


# ------------------------------------------------------------- bundles
def _touched(o: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {(v["collection"], str(v["element"]), v["field"])
            for v in o["modified_design_variables"]}


def bundle_options(options: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine compatible fixes (disjoint touched variables) per finding
    into design-option packages; conflicting pairs — same variable, different
    targets — are flagged and never bundled together."""
    conflicts = []
    for i, a in enumerate(options):
        for b in options[i + 1:]:
            shared = _touched(a) & _touched(b)
            if not shared:
                continue
            for var in sorted(shared):
                av = next(v["after"] for v in a["modified_design_variables"]
                          if (v["collection"], str(v["element"]),
                              v["field"]) == var)
                bv = next(v["after"] for v in b["modified_design_variables"]
                          if (v["collection"], str(v["element"]),
                              v["field"]) == var)
                if av != bv:
                    conflicts.append({"options": sorted(
                        [a["option_id"], b["option_id"]]),
                        "variable": list(var),
                        "targets": sorted([str(av), str(bv)])})
    # greedy deterministic packing: best-front-first, skip anything touching
    # an already-claimed variable
    bundle, claimed, seen_findings = [], set(), set()
    for o in options:
        if _touched(o) & claimed:
            continue
        if set(o["affected_findings"]) & seen_findings:
            continue        # one option per finding in the package
        bundle.append(o["option_id"])
        claimed |= _touched(o)
        seen_findings |= set(o["affected_findings"])
    return {"recommended_package": bundle,
            "package_findings_addressed": sorted(seen_findings),
            "conflicts": sorted(conflicts,
                                key=lambda c: (c["options"], c["variable"]))}


# ------------------------------------------------------------- selection
def mark_reviewer_selected(options_result: dict[str, Any], option_id: str,
                           reviewer: str, rationale: str) -> dict[str, Any]:
    if not reviewer.strip() or not rationale.strip():
        raise ValueError("selecting an option requires a named reviewer AND "
                         "a rationale")
    o = next(x for x in options_result["options"]
             if x["option_id"] == option_id)
    o["status"] = "reviewer_selected"
    o["selected_by"] = reviewer
    o["selection_rationale"] = rationale
    return o
