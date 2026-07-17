"""Deterministic compliance and design-risk checking engine.

Incubator-grade version:
- rule engine makes decisions, not the LLM;
- computed occupancy and graph-based egress checks are supported;
- findings include confidence, risk score, priority, and audit hashes;
- missing data is surfaced as a first-class design risk.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .egress_graph import build_egress_graph, occupied_room_ids, shortest_path
from .evidence import attach_trace_metadata
from .occupancy import estimate_total_occupancy
from .risk import portfolio_summary, score_finding


@dataclass(frozen=True)
class CheckContext:
    design: dict[str, Any]
    rules: list[dict[str, Any]]
    occupancy_profile: dict[str, Any] | None = None


def _status_for_failure(rule: dict[str, Any]) -> str:
    return str(rule.get("severity", "warning")).lower()


def _number(value: Any, default: float | None = None) -> float | None:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _make_finding(
    *,
    rule: dict[str, Any],
    status: str,
    element_type: str,
    element_id: str,
    measured_value: Any,
    required_value: Any,
    unit: str | None = None,
    message: str,
    evidence: dict[str, Any] | None = None,
    confidence: float | None = None,
) -> dict[str, Any]:
    return {
        "finding_id": "",
        "status": status,
        "severity": status if status in {"warning", "fail"} else "info",
        "rule_id": rule.get("rule_id"),
        "rule_name": rule.get("name"),
        "check_type": rule.get("check_type"),
        "clause_reference": rule.get("clause_reference"),
        "element": {"type": element_type, "id": element_id},
        "measured_value": measured_value,
        "required_value": required_value,
        "unit": unit or rule.get("unit"),
        "message": message,
        "rationale": rule.get("rationale"),
        "suggested_actions": rule.get("suggested_actions", []),
        "evidence": evidence or {},
        "risk_weight": rule.get("risk_weight", 1.0),
        "confidence": confidence,
    }


def _room_use_matches(room: dict[str, Any], applies_to: dict[str, Any]) -> bool:
    use = str(room.get("use", "")).lower()
    if "room_use" in applies_to:
        return use in {str(u).lower() for u in applies_to.get("room_use", [])}
    if "room_use_not" in applies_to:
        return use not in {str(u).lower() for u in applies_to.get("room_use_not", [])}
    if "occupancy_group" in applies_to:
        return str(room.get("occupancy_group", "")).lower() in {str(u).lower() for u in applies_to.get("occupancy_group", [])}
    return True


def _index_doors(design: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(door.get("id")): door for door in design.get("doors", []) if door.get("id")}


def _effective_occupant_load(design: dict[str, Any], occupancy_profile: dict[str, Any] | None) -> dict[str, Any]:
    return estimate_total_occupancy(design, occupancy_profile or {"load_factors_m2_per_person": {"default": 10.0}})


Handler = Callable[[dict[str, Any], dict[str, Any], dict[str, Any] | None], list[dict[str, Any]]]


def run_checks(
    design: dict[str, Any],
    rules: list[dict[str, Any]],
    occupancy_profile: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Run all configured rules on a design JSON object."""
    handlers: dict[str, Handler] = {
        "min_room_area": _check_min_room_area,
        "min_room_width": _check_min_room_width,
        "min_door_width": _check_min_door_width,
        "max_travel_distance": _check_max_travel_distance,
        "max_computed_travel_distance": _check_max_computed_travel_distance,
        "min_exit_count_by_occupancy": _check_min_exit_count_by_occupancy,
        "min_egress_capacity": _check_min_egress_capacity,
        "min_corridor_width": _check_min_corridor_width,
        "max_dead_end_corridor": _check_max_dead_end_corridor,
        "exit_separation_ratio": _check_exit_separation_ratio,
        "room_has_door": _check_room_has_door,
        "door_connectivity": _check_door_connectivity,
        "min_setback": _check_min_setback,
        "required_project_fields": _check_required_project_fields,
        "required_room_fields": _check_required_room_fields,
        "unknown_room_use": _check_unknown_room_use,
        "accessible_door_width": _check_accessible_door_width,
        "fire_rating_presence": _check_fire_rating_presence,
    }

    findings: list[dict[str, Any]] = []
    active_rules = [r for r in rules if r.get("enabled", True)]
    for rule in active_rules:
        check_type = str(rule.get("check_type"))
        handler = handlers.get(check_type)
        if handler is None:
            findings.append(_make_finding(
                rule=rule,
                status="info",
                element_type="rule",
                element_id=str(rule.get("rule_id", "unknown")),
                measured_value=None,
                required_value=None,
                message=f"Rule type '{check_type}' is not implemented in this prototype.",
                evidence={"rule": rule},
                confidence=0.2,
            ))
        else:
            findings.extend(handler(design, rule, occupancy_profile))

    findings = [score_finding(f, _rule_by_id(active_rules, f.get("rule_id"))) for f in findings]
    findings = attach_trace_metadata(findings, design, active_rules)
    findings.sort(key=lambda f: (str(f.get("priority", "P4")), -float(f.get("risk_score", 0))))
    findings = _assign_ids(findings)
    return findings


def _rule_by_id(rules: list[dict[str, Any]], rule_id: str | None) -> dict[str, Any] | None:
    for rule in rules:
        if rule.get("rule_id") == rule_id:
            return rule
    return None


def _assign_ids(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for i, finding in enumerate(findings, start=1):
        finding["finding_id"] = f"F-{i:03d}"
    return findings


def summarize_findings(findings: list[dict[str, Any]]) -> dict[str, Any]:
    return portfolio_summary(findings)


def _check_min_room_area(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    threshold = _number(rule.get("threshold"), 0.0)
    applies_to = rule.get("applies_to", {})
    for room in design.get("rooms", []):
        if not _room_use_matches(room, applies_to):
            continue
        area = _number(room.get("area_m2"))
        if area is None:
            out.append(_make_finding(
                rule=rule, status="warning", element_type="room", element_id=str(room.get("id", "unknown")),
                measured_value=None, required_value=threshold,
                message="Room area is missing; minimum area cannot be verified.",
                evidence={"room": room}, confidence=0.35,
            ))
        elif area < float(threshold or 0):
            out.append(_make_finding(
                rule=rule, status=_status_for_failure(rule), element_type="room", element_id=str(room.get("id", "unknown")),
                measured_value=area, required_value=threshold,
                message=f"{room.get('name', room.get('id'))} area is {area:.2f} m², below the required {float(threshold):.2f} m².",
                evidence={"source": "explicit_input", "room_use": room.get("use"), "area_m2": area},
            ))
    return out


def _check_min_room_width(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    threshold = _number(rule.get("threshold"), 0.0)
    applies_to = rule.get("applies_to", {})
    for room in design.get("rooms", []):
        if not _room_use_matches(room, applies_to):
            continue
        width = _number(room.get("width_m"))
        if width is None:
            out.append(_make_finding(rule=rule, status="warning", element_type="room", element_id=str(room.get("id", "unknown")), measured_value=None, required_value=threshold, message="Room width is missing; minimum width cannot be verified.", evidence={"room": room}, confidence=0.35))
        elif width < float(threshold or 0):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="room", element_id=str(room.get("id", "unknown")), measured_value=width, required_value=threshold, message=f"{room.get('name', room.get('id'))} width is {width:.2f} m, below the required {float(threshold):.2f} m.", evidence={"source": "explicit_input", "room_use": room.get("use"), "width_m": width}))
    return out


def _check_min_door_width(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    threshold = _number(rule.get("threshold"), 0.0)
    applies_to = rule.get("applies_to", {})
    for door in design.get("doors", []):
        if applies_to.get("is_egress") is True and not door.get("is_egress", False):
            continue
        width = _number(door.get("width_m"))
        if width is None:
            out.append(_make_finding(rule=rule, status="warning", element_type="door", element_id=str(door.get("id", "unknown")), measured_value=None, required_value=threshold, message="Door width is missing; egress width cannot be verified.", evidence={"door": door}, confidence=0.35))
        elif width < float(threshold or 0):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="door", element_id=str(door.get("id", "unknown")), measured_value=width, required_value=threshold, message=f"Door {door.get('id')} width is {width:.2f} m, below the required {float(threshold):.2f} m.", evidence={"source": "explicit_input", "is_egress": door.get("is_egress"), "width_m": width, "connects": door.get("connects")}))
    return out


def _check_accessible_door_width(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    threshold = _number(rule.get("threshold"), 0.0)
    for door in design.get("doors", []):
        if not door.get("on_accessible_route", False):
            continue
        width = _number(door.get("width_m"))
        if width is None or width < float(threshold or 0):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="door", element_id=str(door.get("id", "unknown")), measured_value=width, required_value=threshold, message=f"Accessible-route door {door.get('id')} clear width is missing or below the configured threshold.", evidence={"source": "explicit_input", "on_accessible_route": door.get("on_accessible_route"), "width_m": width}, confidence=0.75 if width is not None else 0.35))
    return out


def _check_max_travel_distance(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    threshold = _number(rule.get("threshold"), 0.0)
    for path in design.get("egress_paths", []):
        distance = _number(path.get("distance_m"))
        if distance is None:
            out.append(_make_finding(rule=rule, status="warning", element_type="egress_path", element_id=str(path.get("from", "unknown")), measured_value=None, required_value=threshold, message="Travel distance is missing; egress distance cannot be verified.", evidence={"egress_path": path}, confidence=0.3))
        elif distance > float(threshold or 0):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="egress_path", element_id=str(path.get("from", "unknown")), measured_value=distance, required_value=threshold, message=f"Travel distance from {path.get('from')} to {path.get('to_exit')} is {distance:.2f} m, above the allowed {float(threshold):.2f} m.", evidence={"source": "explicit_input", "from": path.get("from"), "to_exit": path.get("to_exit"), "distance_m": distance}))
    return out


def _check_max_computed_travel_distance(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    threshold = _number(rule.get("threshold"), 0.0)
    graph = build_egress_graph(design)
    exit_ids = {str(e.get("id")) for e in design.get("exits", []) if e.get("id")}
    if not exit_ids:
        return [_make_finding(rule=rule, status="warning", element_type="project", element_id="exits", measured_value=0, required_value=1, message="No exits were provided, so computed travel distance cannot be verified.", evidence={"computed_from": "egress_graph", "graph_nodes": list(graph.keys())}, confidence=0.4)]
    for room_id in occupied_room_ids(design):
        path = shortest_path(graph, room_id, exit_ids)
        if path is None:
            out.append(_make_finding(rule=rule, status="fail", element_type="room", element_id=room_id, measured_value=None, required_value=f"≤ {threshold} m to an exit", message=f"No graph path from occupied room {room_id} to any exit was found.", evidence={"computed_from": "egress_graph", "room_id": room_id, "exits": sorted(exit_ids)}, confidence=0.72))
        elif float(path["distance_m"]) > float(threshold or 0):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="room", element_id=room_id, measured_value=path["distance_m"], required_value=threshold, message=f"Computed shortest egress path from {room_id} to {path['to_exit']} is {path['distance_m']:.2f} m, above the allowed {float(threshold):.2f} m.", evidence={"computed_from": "egress_graph", **path}, confidence=0.82))
    return out


def _check_min_exit_count_by_occupancy(design: dict[str, Any], rule: dict[str, Any], profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    condition = rule.get("condition", {})
    threshold_exits = int(rule.get("threshold", 2))
    occ = _effective_occupant_load(design, profile)
    occupant_load = float(occ["occupant_load"])
    trigger = _number(condition.get("occupant_load_gt"), float("inf"))
    if occupant_load > float(trigger or 0):
        exit_count = len(design.get("exits", []))
        if exit_count < threshold_exits:
            return [_make_finding(rule=rule, status=_status_for_failure(rule), element_type="project", element_id=str(design.get("project", {}).get("name", "project")), measured_value=exit_count, required_value=threshold_exits, message=f"Estimated occupant load is {occupant_load:.0f}, requiring at least {threshold_exits} exits in the demo profile; only {exit_count} exit(s) were provided.", evidence={"occupant_load": occupant_load, "occupant_load_source": occ["source"], "exit_ids": [e.get("id") for e in design.get("exits", [])], "room_estimates": occ.get("room_estimates")}, confidence=0.82 if occ["source"] == "computed_from_room_areas" else 0.9)]
    return []


def _check_min_egress_capacity(design: dict[str, Any], rule: dict[str, Any], profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    occ = _effective_occupant_load(design, profile)
    occupant_load = float(occ["occupant_load"])
    total_capacity = sum(float(e.get("capacity_people", 0) or 0) for e in design.get("exits", []))
    if total_capacity and total_capacity < occupant_load:
        return [_make_finding(rule=rule, status=_status_for_failure(rule), element_type="project", element_id="egress_capacity", measured_value=total_capacity, required_value=occupant_load, unit="people", message=f"Total listed exit capacity is {total_capacity:.0f} people, below estimated occupant load of {occupant_load:.0f} people.", evidence={"occupant_load": occupant_load, "occupant_load_source": occ["source"], "exit_capacities": {e.get("id"): e.get("capacity_people") for e in design.get("exits", [])}}, confidence=0.75)]
    if not total_capacity:
        return [_make_finding(rule=rule, status="info", element_type="project", element_id="egress_capacity", measured_value=None, required_value="exit capacity metadata", unit="people", message="Exit capacity metadata is missing, so egress capacity cannot be verified.", evidence={"exits": design.get("exits", [])}, confidence=0.35)]
    return []


def _check_min_corridor_width(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    threshold = _number(rule.get("threshold"), 0.0)
    for corridor in design.get("corridors", []):
        width = _number(corridor.get("width_m"))
        if width is None:
            out.append(_make_finding(rule=rule, status="warning", element_type="corridor", element_id=str(corridor.get("id", "unknown")), measured_value=None, required_value=threshold, message="Corridor width is missing; minimum corridor width cannot be verified.", evidence={"corridor": corridor}, confidence=0.3))
        elif width < float(threshold or 0):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="corridor", element_id=str(corridor.get("id", "unknown")), measured_value=width, required_value=threshold, message=f"Corridor {corridor.get('id')} width is {width:.2f} m, below the required {float(threshold):.2f} m.", evidence={"source": "explicit_input", "width_m": width}))
    return out


def _check_max_dead_end_corridor(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    threshold = _number(rule.get("threshold"), 0.0)
    for corridor in design.get("corridors", []):
        length = _number(corridor.get("dead_end_length_m"))
        if length is not None and length > float(threshold or 0):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="corridor", element_id=str(corridor.get("id", "unknown")), measured_value=length, required_value=threshold, message=f"Dead-end length in corridor {corridor.get('id')} is {length:.2f} m, above the configured {float(threshold):.2f} m limit.", evidence={"source": "explicit_input", "dead_end_length_m": length}))
    return out


def _check_exit_separation_ratio(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    exits = design.get("exits", [])
    if len(exits) < 2:
        return []
    diag = _number(design.get("project", {}).get("floor_diagonal_m"))
    separation = _number(design.get("project", {}).get("exit_separation_m"))
    ratio = _number(rule.get("threshold"), 0.5)
    if diag is None or separation is None:
        return [_make_finding(rule=rule, status="info", element_type="project", element_id="exit_separation", measured_value=None, required_value=f">= {ratio} × floor diagonal", message="Exit separation could not be verified because floor diagonal or exit separation metadata is missing.", evidence={"floor_diagonal_m": diag, "exit_separation_m": separation}, confidence=0.3)]
    required = float(diag) * float(ratio or 0)
    if separation < required:
        return [_make_finding(rule=rule, status=_status_for_failure(rule), element_type="project", element_id="exit_separation", measured_value=separation, required_value=round(required, 2), unit="m", message=f"Exit separation is {separation:.2f} m; configured minimum is {required:.2f} m based on the floor diagonal.", evidence={"source": "explicit_input", "floor_diagonal_m": diag, "ratio": ratio, "exit_separation_m": separation})]
    return []


def _check_room_has_door(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    applies_to = rule.get("applies_to", {})
    door_index = _index_doors(design)
    for room in design.get("rooms", []):
        if not _room_use_matches(room, applies_to):
            continue
        door_ids = room.get("doors", []) or []
        valid_doors = [d for d in door_ids if str(d) in door_index]
        if len(valid_doors) < 1:
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="room", element_id=str(room.get("id", "unknown")), measured_value=len(valid_doors), required_value=1, message=f"Occupied room {room.get('id')} has no valid door/access connection in the input.", evidence={"source": "explicit_input", "room_use": room.get("use"), "listed_doors": door_ids, "valid_doors": valid_doors}))
    return out


def _check_door_connectivity(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    threshold = int(rule.get("threshold", 2))
    for door in design.get("doors", []):
        connects = door.get("connects", []) or []
        if len(connects) < threshold:
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="door", element_id=str(door.get("id", "unknown")), measured_value=len(connects), required_value=threshold, message=f"Door {door.get('id')} has {len(connects)} connection(s); expected at least {threshold}.", evidence={"source": "explicit_input", "connects": connects}))
    return out


def _check_min_setback(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    applies_to = rule.get("applies_to", {})
    key = applies_to.get("setback_key")
    if not key:
        return []
    setbacks = design.get("setbacks", {}) or {}
    measured = _number(setbacks.get(key))
    threshold = _number(rule.get("threshold"), 0.0)
    if measured is None:
        return [_make_finding(rule=rule, status="warning", element_type="setback", element_id=str(key), measured_value=None, required_value=threshold, message=f"Setback '{key}' is missing; setback compliance cannot be verified.", evidence={"setbacks": setbacks}, confidence=0.3)]
    if measured < float(threshold or 0):
        return [_make_finding(rule=rule, status=_status_for_failure(rule), element_type="setback", element_id=str(key), measured_value=measured, required_value=threshold, message=f"Setback '{key}' is {measured:.2f} m, below the configured {float(threshold):.2f} m minimum.", evidence={"source": "explicit_input", "setback_key": key, "measured_m": measured})]
    return []


def _check_required_project_fields(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    required = rule.get("required_fields", []) or []
    project = design.get("project", {})
    missing = [field for field in required if not project.get(field)]
    if missing:
        return [_make_finding(rule=rule, status=_status_for_failure(rule), element_type="project", element_id="metadata", measured_value=missing, required_value=required, message=f"Missing project metadata fields: {', '.join(missing)}.", evidence={"missing_fields": missing, "project": project}, confidence=0.9)]
    return []


def _check_required_room_fields(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    required = rule.get("required_fields", []) or []
    for room in design.get("rooms", []):
        missing = [field for field in required if room.get(field) in (None, "", [])]
        if missing:
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="room", element_id=str(room.get("id", "unknown")), measured_value=missing, required_value=required, message=f"Room {room.get('id')} is missing required model fields: {', '.join(missing)}.", evidence={"missing_fields": missing, "room": room}, confidence=0.9))
    return out


def _check_unknown_room_use(design: dict[str, Any], rule: dict[str, Any], profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    known = set((profile or {}).get("load_factors_m2_per_person", {}).keys()) | {"storage", "shaft", "void", "service", "mechanical"}
    known.discard("default")
    for room in design.get("rooms", []):
        use = str(room.get("use", "")).lower()
        if not use or (known and use not in known):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="room", element_id=str(room.get("id", "unknown")), measured_value=use or None, required_value="recognized room use", message=f"Room {room.get('id')} has an unknown or missing use classification: '{use or 'missing'}'.", evidence={"room_use": use, "known_uses": sorted(known)}, confidence=0.9))
    return out


def _check_fire_rating_presence(design: dict[str, Any], rule: dict[str, Any], _profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out = []
    applies_to = rule.get("applies_to", {})
    threshold = _number(rule.get("threshold"), 60)
    for room in design.get("rooms", []):
        if not _room_use_matches(room, applies_to):
            continue
        rating = _number(room.get("fire_rating_min"))
        if rating is None or rating < float(threshold or 0):
            out.append(_make_finding(rule=rule, status=_status_for_failure(rule), element_type="room", element_id=str(room.get("id", "unknown")), measured_value=rating, required_value=threshold, unit="minutes", message=f"Room {room.get('id')} requires fire-rating metadata of at least {float(threshold):.0f} minutes in the demo profile.", evidence={"room_use": room.get("use"), "fire_rating_min": rating}, confidence=0.7 if rating is not None else 0.35))
    return out
