"""Transportation and Site Access Screening (TRA-*).

Converts transportation from the platform's last roadmap discipline into an
owned, deterministic screening layer. The module performs **no traffic
engineering** — no trip generation, no capacity analysis, no simulation — and
says so in every finding. What it screens deterministically is whether site
access, circulation, parking/loading/drop-off, pedestrian safety, service,
emergency and construction access are *conceptually addressed*: declared where
declaration is the deliverable, geometrically conflict-free where structured
geometry exists, and flagged as requires-review where a threshold (e.g. a TIS
trigger) does not exist in the selected profile — never faked as compliance.

The one genuinely computational check is pedestrian/vehicle conflict: where
pedestrian routes and internal roads both carry polylines, a 2-D segment
intersection test finds crossings, and any crossing without a declared
controlled crossing point is a High conflict. Declared-only data (a route
flagged ``crosses_vehicle_route`` with no control) reaches the same finding
without geometry. Everything else follows the screening pattern established by
the structural and geotechnical modules: relevance gating, finding_type
vocabulary, statuses info/warning only, ``clause_reference: null`` (screening
cites governance scope, not code content), mandatory human review, and a scope
gate — a design with no site or transport context is not screened at all.

Extended schema (all optional): ``site_access_points[]`` (id, type in
vehicular/pedestrian/service/emergency/construction, width_m, geometry,
distance_to_intersection_m, sight_distance_basis), ``adjacent_roads[]``
(classification, direction), ``internal_roads[]`` (id, width_m, polyline,
dead_end, serves), ``parking`` {count_basis, accessible_basis, bicycle},
``loading`` {bays_basis}, ``dropoff`` {capacity_basis}, ``pedestrian_routes[]``
(id, polyline, crosses_vehicle_route, controlled_crossing, accessible,
continuous_sidewalk), ``accessible_routes[]``, ``fire_access`` {required,
route, width_m, turning_area, hydrant_interface, egress_discharge_reviewed},
``service_access`` {route, waste_route}, ``traffic_study`` {required,
trip_generation_basis, public_transport_interface}, ``construction_logistics``
{access_route, staging_area, temporary_traffic_management}, plus the design
basis transport fields (site_access_type, road_classification, parking_basis,
fire_truck_access_required, traffic_impact_study_required,
pedestrian_access_strategy, service_vehicle_strategy).
"""
from __future__ import annotations

from typing import Any

_CL = None  # screening findings cite governance scope, not code content

_TYPE_STATUS = {"missing_information": "info", "requires_review": "warning",
                "conceptual_risk": "warning", "advisory": "info"}

_DROPOFF_USES = ("school", "hospital", "hotel", "clinic", "kindergarten")


def _f(idx: int, rule: str, element: str, ftype: str, severity: str,
       explanation: str, action: str, calc: dict[str, Any] | None = None
       ) -> dict[str, Any]:
    return {"finding_id": f"TS-{idx:03d}", "rule_id": rule,
            "discipline": "transportation",
            "element": {"id": element, "type": "site_access"},
            "status": _TYPE_STATUS[ftype], "finding_type": ftype,
            "severity": severity, "human_reviewer_required": True,
            "clause_reference": _CL,
            "calculation": calc or {},
            "explanation": {"answer": explanation
                            + " [Early-stage screening only: no traffic "
                              "engineering was performed — trip generation, "
                              "capacity and simulation require a transportation "
                              "specialist.]"},
            "recommended_action": action}


def _seg_intersect(p1, p2, p3, p4) -> bool:
    """2-D segment intersection (proper crossings; shared endpoints excluded)."""
    def d(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2 = d(p3, p4, p1), d(p3, p4, p2)
    d3, d4 = d(p1, p2, p3), d(p1, p2, p4)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


def _poly(obj: dict[str, Any]) -> list[tuple[float, float]]:
    return [(float(p["x"]), float(p["y"]))
            for p in obj.get("polyline") or [] if "x" in p and "y" in p]


def _relevant(d: dict[str, Any], basis: dict[str, Any]) -> bool:
    return any(d.get(k) for k in (
        "site_access_points", "adjacent_roads", "internal_roads", "parking",
        "loading", "dropoff", "pedestrian_routes", "accessible_routes",
        "fire_access", "service_access", "traffic_study",
        "construction_logistics", "site")) \
        or any(basis.get(k) not in (None, "", False) for k in (
            "site_access_type", "road_classification", "parking_basis",
            "fire_truck_access_required", "traffic_impact_study_required"))


def screen_transportation(design: dict[str, Any],
                          basis: dict[str, Any] | None = None,
                          profile: dict[str, Any] | None = None
                          ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    d = design or {}
    basis = basis or d.get("design_basis") or {}
    if not _relevant(d, basis):
        return [], {"applicable": False,
                    "note": "no site or transport context in the design model "
                            "or basis — screening not applicable"}
    out: list[dict[str, Any]] = []
    i = 0

    def add(*args: Any, **kw: Any) -> None:
        nonlocal i
        i += 1
        out.append(_f(i, *args, **kw))

    aps = d.get("site_access_points") or []
    roads = d.get("adjacent_roads") or []
    internal = d.get("internal_roads") or []
    fire = d.get("fire_access") or {}
    service = d.get("service_access") or {}
    occ = str(basis.get("occupancy_classification") or "").lower()
    storeys = len(d.get("storeys") or [])
    gfa = float(basis.get("gross_floor_area") or 0)

    # ---------------- A. site access definition ----------------
    if not aps and not basis.get("site_access_type"):
        add("TRA-SITE-ACCESS-MISSING", "site_access", "missing_information",
            "High", "No site entrances/exits are defined and no access type is "
            "declared: vehicular, pedestrian, service, emergency and "
            "construction access are all unaddressed.",
            "Define site access points with their types (vehicular, pedestrian, "
            "service, emergency, construction).", {})
    elif aps:
        untyped = [str(a.get("id", "?")) for a in aps if not a.get("type")]
        if untyped:
            add("TRA-SITE-ACCESS-MISSING", "access_types", "missing_information",
                "Medium", f"Access point(s) without a declared type: "
                f"{', '.join(untyped)}.",
                "Declare each access point's type.", {"untyped": untyped})
    if not roads and not basis.get("road_classification"):
        add("TRA-ROAD-CLASS-MISSING", "adjacent_roads", "missing_information",
            "Medium", "Adjacent road classification is not stated; driveway "
            "geometry, sight distance and TIS triggers all depend on it.",
            "State the adjacent road classification(s) and circulation "
            "direction (one-way/two-way).", {})
    elif roads and not all(r.get("direction") for r in roads):
        add("TRA-ROAD-CLASS-MISSING", "circulation_direction", "advisory",
            "Low", "One-way/two-way circulation is not stated for every "
            "adjacent road.",
            "State circulation direction per adjacent road.", {})

    # ---------------- B. driveway and junction ----------------
    if aps:
        veh = [a for a in aps if str(a.get("type", "")) in
               ("vehicular", "service", "construction", "emergency")]
        geom_missing = [str(a.get("id", "?")) for a in veh
                        if not (a.get("width_m") and a.get("geometry"))]
        if geom_missing:
            add("TRA-DRIVEWAY-GEOMETRY-MISSING", "driveways",
                "missing_information", "Medium",
                "Driveway width and entry/exit geometry are not stated for: "
                + ", ".join(geom_missing) + ".",
                "State driveway widths and entry/exit geometry.",
                {"missing": geom_missing})
        sight_missing = [str(a.get("id", "?")) for a in veh
                         if not a.get("sight_distance_basis")]
        if sight_missing:
            add("TRA-SIGHT-DISTANCE-MISSING", "sight_distance",
                "missing_information", "Medium",
                "Sight distance basis is not stated for vehicular access "
                "point(s): " + ", ".join(sight_missing) + ".",
                "State the sight distance basis per the adjacent road "
                "classification and design speed.", {"missing": sight_missing})
        near = [str(a.get("id", "?")) for a in veh
                if a.get("distance_to_intersection_m") is None]
        if near:
            add("TRA-DRIVEWAY-GEOMETRY-MISSING", "junction_spacing",
                "requires_review", "Medium",
                "Distance from intersection/property line is not stated for: "
                + ", ".join(near) + "; junction spacing adequacy cannot be "
                "screened.",
                "State access spacing from intersections and property lines.",
                {"missing": near})
        if len(veh) >= 2 and not d.get("turning_movements"):
            add("TRA-DRIVEWAY-GEOMETRY-MISSING", "multi_access_coordination",
                "advisory", "Low",
                f"{len(veh)} vehicular access points with no turning-movement "
                f"coordination stated.",
                "Coordinate permitted movements across the access points.", {})

    # ---------------- C. internal circulation ----------------
    if internal:
        gaps = []
        if not all(r.get("width_m") for r in internal):
            gaps.append("internal road widths")
        dead = [str(r.get("id", "?")) for r in internal if r.get("dead_end")
                and not r.get("turning_head")]
        served = {s for r in internal for s in (r.get("serves") or [])}
        for label, key in [("fire truck route", "fire"),
                           ("service/loading route", "service"),
                           ("waste collection route", "waste"),
                           ("drop-off route", "dropoff")]:
            if key not in served and not (key == "fire" and fire.get("route")) \
                    and not (key == "service" and service.get("route")) \
                    and not (key == "waste" and service.get("waste_route")):
                gaps.append(label)
        if not d.get("queueing") and any("gate" in str(a.get("control", ""))
                                         for a in aps):
            gaps.append("queueing/storage space at controlled access")
        if gaps or dead:
            add("TRA-INTERNAL-CIRCULATION-INCOMPLETE", "internal_roads",
                "missing_information", "Medium",
                "Internal circulation is incomplete: "
                + "; ".join(gaps)
                + (f"; dead-end road(s) without turning head: {', '.join(dead)}"
                   if dead else "") + ".",
                "Complete the internal circulation statement (widths, routes "
                "by function, turning provisions).",
                {"gaps": gaps, "dead_ends": dead})

    # ---------------- D. parking / loading / drop-off ----------------
    park = d.get("parking") or {}
    if not (park.get("count_basis") or basis.get("parking_basis")):
        add("TRA-PARKING-BASIS-MISSING", "parking", "missing_information",
            "Medium", "Parking count basis is not stated (rate, jurisdiction "
            "requirement, or demand study).",
            "State the parking provision basis.", {})
    if (park or basis.get("parking_basis")) and not park.get("accessible_basis"):
        add("TRA-ACCESSIBLE-PARKING-BASIS-MISSING", "accessible_parking",
            "missing_information", "Medium",
            "Accessible parking basis is not stated.",
            "State the accessible parking count and location basis, and its "
            "route to the entrance.", {})
    if not (d.get("loading") or {}).get("bays_basis") \
            and not basis.get("loading_dropoff_requirements"):
        add("TRA-LOADING-BASIS-MISSING", "loading", "missing_information",
            "Medium", "Loading bay requirements are not stated.",
            "State loading bay provision and the service vehicle design "
            "vehicle.", {})
    dropoff_relevant = any(u in occ for u in _DROPOFF_USES) or storeys >= 10
    if dropoff_relevant and not (d.get("dropoff") or {}).get("capacity_basis"):
        add("TRA-DROPOFF-BASIS-MISSING", "dropoff", "missing_information",
            "High" if any(u in occ for u in ("school", "hospital")) else "Medium",
            f"Drop-off/pick-up capacity basis is missing for a use that "
            f"generates concentrated arrivals ({occ or f'{storeys} storeys'}).",
            "State drop-off capacity, geometry and queuing basis.", {})

    # ---------------- E. pedestrian and accessibility interface ----------------
    peds = d.get("pedestrian_routes") or []
    if aps and not any(str(a.get("type")) == "pedestrian" for a in aps) \
            and not peds:
        add("TRA-PEDESTRIAN-CONFLICT-RISK", "pedestrian_entry",
            "missing_information", "Medium",
            "No pedestrian entry or routes are defined; pedestrians will use "
            "the vehicular access by default.",
            "Define pedestrian entries and routes separated from vehicles.", {})
    # geometric conflicts: pedestrian polylines crossing internal roads
    for pr in peds:
        pp = _poly(pr)
        declared = pr.get("crosses_vehicle_route")
        controlled = pr.get("controlled_crossing")
        hit_road = None
        for rd in internal:
            rp = _poly(rd)
            for a, b in zip(pp, pp[1:]):
                for c, e in zip(rp, rp[1:]):
                    if _seg_intersect(a, b, c, e):
                        hit_road = str(rd.get("id", "?"))
                        break
                if hit_road:
                    break
            if hit_road:
                break
        if (hit_road or declared) and not controlled:
            add("TRA-PEDESTRIAN-CONFLICT-RISK", str(pr.get("id", "?")),
                "conceptual_risk", "High",
                f"Pedestrian route {pr.get('id', '?')} crosses a vehicle route"
                + (f" ({hit_road}, geometric intersection)" if hit_road else
                   " (declared)")
                + " with no controlled crossing.",
                "Provide a controlled crossing (raised table, marked crossing, "
                "signal as appropriate) or reroute.",
                {"vehicle_route": hit_road, "declared": bool(declared)})
        if pr.get("continuous_sidewalk") is None:
            add("TRA-PEDESTRIAN-CONFLICT-RISK", f"{pr.get('id', '?')}_sidewalk",
                "advisory", "Low",
                f"Sidewalk continuity is not stated for route {pr.get('id', '?')}.",
                "State sidewalk continuity and crossing points.", {})
    if (park or d.get("dropoff")) and not d.get("accessible_routes"):
        add("TRA-PEDESTRIAN-CONFLICT-RISK", "accessible_route",
            "missing_information", "Medium",
            "No accessible route is defined from parking/drop-off to the "
            "building entrance (universal access link).",
            "Define the accessible route from parking and drop-off to the "
            "entrance.", {})

    # ---------------- F. emergency and fire access ----------------
    fire_required = fire.get("required") is True \
        or basis.get("fire_truck_access_required") is True
    if fire_required:
        gaps = [label for key, label in [
            ("route", "access route"),
            ("width_m", "route width/clearance basis"),
            ("turning_area", "apparatus turning area")] if not fire.get(key)]
        if gaps:
            add("TRA-FIRE-ACCESS-MISSING", "fire_access",
                "missing_information", "High",
                "Fire truck access is required but the basis is incomplete: "
                + ", ".join(gaps) + ".",
                "State the fire access route, width/clearance and turning "
                "provisions per the fire service requirements.",
                {"missing": gaps})
        if not fire.get("hydrant_interface"):
            add("TRA-FIRE-ACCESS-MISSING", "hydrant_interface", "advisory",
                "Low", "Hydrant / fire access interface is not stated.",
                "Coordinate hydrant positions with the fire access route.", {})
        if not fire.get("egress_discharge_reviewed"):
            add("TRA-FIRE-ACCESS-MISSING", "egress_discharge",
                "requires_review", "Medium",
                "Conflicts between emergency egress discharge and vehicle "
                "circulation have not been reviewed.",
                "Review egress discharge points against vehicle routes.", {})
    elif fire.get("required") is None \
            and basis.get("fire_truck_access_required") in (None, ""):
        add("TRA-FIRE-ACCESS-MISSING", "fire_access_requirement",
            "requires_review", "Medium",
            "Whether fire truck access is required is itself undeclared.",
            "Declare the fire service access requirement in the design basis.",
            {})
    if not service.get("route") and (d.get("loading") or internal):
        add("TRA-SERVICE-ACCESS-MISSING", "service_access",
            "missing_information", "Medium",
            "Service vehicle route is not stated.",
            "State the service/waste vehicle routes and design vehicles.", {})

    # ---------------- G. traffic impact study ----------------
    tis = d.get("traffic_study") or {}
    thresholds = (profile or {}).get("tis_thresholds")
    if tis.get("required") is True or basis.get("traffic_impact_study_required") is True:
        gaps = [label for key, label in [
            ("trip_generation_basis", "peak-hour trip generation basis"),
            ("public_transport_interface", "public transport interface")]
            if not tis.get(key)]
        if gaps:
            add("TRA-TIS-REQUIRES-REVIEW", "traffic_study",
                "missing_information", "Medium",
                "A traffic impact study is required but its basis is "
                "incomplete: " + ", ".join(gaps) + ".",
                "Complete the TIS basis with the transportation specialist.",
                {"missing": gaps})
    elif not thresholds:
        add("TRA-TIS-REQUIRES-REVIEW", "tis_threshold", "requires_review",
            "Medium",
            "No TIS trigger thresholds exist in the selected profile, so "
            "whether a traffic impact study is required cannot be determined "
            "from project type/scale — this is flagged for review, not passed.",
            "Confirm the TIS requirement against the jurisdiction's trigger "
            "thresholds with a transportation specialist.",
            {"gfa_m2": gfa or None, "storeys": storeys or None})

    # ---------------- H. construction / logistics ----------------
    large = gfa >= 10000 or storeys >= 8
    logi = d.get("construction_logistics") or {}
    if large:
        gaps = [label for key, label in [
            ("access_route", "construction access route"),
            ("staging_area", "crane/delivery staging area"),
            ("temporary_traffic_management", "temporary traffic management "
             "statement")] if not logi.get(key)]
        if gaps:
            add("TRA-CONSTRUCTION-ACCESS-MISSING", "construction_logistics",
                "advisory", "Medium",
                f"Large project ({int(gfa)} m² / {storeys} storeys) with "
                f"construction logistics unaddressed: " + ", ".join(gaps) + ".",
                "Identify construction access, staging and temporary traffic "
                "management at the next stage.", {"missing": gaps})

    counts = {"high": sum(1 for f in out if f["severity"] == "High"),
              "medium": sum(1 for f in out if f["severity"] == "Medium"),
              "low": sum(1 for f in out if f["severity"] == "Low")}
    summary = {
        "applicable": True,
        "site_access": "defined" if aps or basis.get("site_access_type")
        else "NOT DEFINED",
        "fire_access": ("required — basis "
                        + ("complete" if fire_required and not any(
                            f["rule_id"] == "TRA-FIRE-ACCESS-MISSING"
                            and f["severity"] == "High" for f in out)
                           else "INCOMPLETE") if fire_required
                        else "requirement UNDECLARED"
                        if basis.get("fire_truck_access_required") in (None, "")
                        and fire.get("required") is None else "not required"),
        "pedestrian_conflicts": sum(1 for f in out
                                    if f["rule_id"] == "TRA-PEDESTRIAN-CONFLICT-RISK"
                                    and f["severity"] == "High"),
        "parking_loading_dropoff": "stated" if not any(
            f["rule_id"] in ("TRA-PARKING-BASIS-MISSING",
                             "TRA-LOADING-BASIS-MISSING",
                             "TRA-DROPOFF-BASIS-MISSING") for f in out)
        else "basis INCOMPLETE",
        "tis": "requires review" if any(
            f["rule_id"] == "TRA-TIS-REQUIRES-REVIEW" for f in out) else "addressed",
        "counts": counts,
        "limitation": "site-access screening only — no traffic engineering "
                      "performed; trip generation, capacity and simulation "
                      "require a transportation specialist",
    }
    return out, summary
