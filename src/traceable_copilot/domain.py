"""v0.10 typed domain layer for design-review inputs.

The earlier prototype intentionally used plain dictionaries so it stayed easy to
inspect.  This module adds a stricter typed boundary without adding third-party
dependencies.  It gives the rest of the platform a stable internal model while
still accepting the same JSON input files.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass(frozen=True)
class ProjectModel:
    name: str = "Unnamed Project"
    building_type: str = "unknown"
    jurisdiction: str = "unknown"
    code_profile: str = "unknown"
    design_stage: str = "schematic"
    floor_diagonal_m: float | None = None
    exit_separation_m: float | None = None


@dataclass(frozen=True)
class RoomModel:
    id: str
    use: str = "unknown"
    name: str | None = None
    area_m2: float | None = None
    width_m: float | None = None
    doors: tuple[str, ...] = ()
    fire_rating_min: float | None = None


@dataclass(frozen=True)
class DoorModel:
    id: str
    width_m: float | None = None
    connects: tuple[str, ...] = ()
    is_egress: bool = False
    on_accessible_route: bool | None = None


@dataclass(frozen=True)
class CorridorModel:
    id: str
    width_m: float | None = None
    dead_end_length_m: float | None = None


@dataclass(frozen=True)
class ExitModel:
    id: str
    capacity_people: int | None = None
    serves: tuple[str, ...] = ()


@dataclass(frozen=True)
class EdgeModel:
    source: str
    target: str
    distance_m: float = 1.0
    edge_type: str = "adjacency"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DesignModel:
    project: ProjectModel
    rooms: tuple[RoomModel, ...]
    doors: tuple[DoorModel, ...]
    corridors: tuple[CorridorModel, ...]
    exits: tuple[ExitModel, ...]
    adjacency: tuple[EdgeModel, ...]
    raw: dict[str, Any]

    @property
    def room_index(self) -> dict[str, RoomModel]:
        return {room.id: room for room in self.rooms}

    @property
    def door_index(self) -> dict[str, DoorModel]:
        return {door.id: door for door in self.doors}

    @property
    def exit_ids(self) -> set[str]:
        return {exit_obj.id for exit_obj in self.exits}

    @property
    def all_node_ids(self) -> set[str]:
        return {r.id for r in self.rooms} | {c.id for c in self.corridors} | self.exit_ids


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _tuple(value: Iterable[Any] | None) -> tuple[str, ...]:
    return tuple(str(v) for v in (value or []) if v is not None and str(v) != "")


def bind_design_model(design: dict[str, Any]) -> DesignModel:
    """Convert a loose JSON design case into an immutable internal model."""
    project = design.get("project", {}) or {}
    project_model = ProjectModel(
        name=str(project.get("name", "Unnamed Project")),
        building_type=str(project.get("building_type", "unknown")),
        jurisdiction=str(project.get("jurisdiction", "unknown")),
        code_profile=str(project.get("code_profile", "unknown")),
        design_stage=str(project.get("design_stage", "schematic")),
        floor_diagonal_m=_float(project.get("floor_diagonal_m")),
        exit_separation_m=_float(project.get("exit_separation_m")),
    )
    rooms = tuple(
        RoomModel(
            id=str(room.get("id", f"room_{i}")),
            use=str(room.get("use", "unknown")),
            name=str(room.get("name")) if room.get("name") is not None else None,
            area_m2=_float(room.get("area_m2")),
            width_m=_float(room.get("width_m")),
            doors=_tuple(room.get("doors")),
            fire_rating_min=_float(room.get("fire_rating_min")),
        )
        for i, room in enumerate(design.get("rooms", []), start=1)
    )
    doors = tuple(
        DoorModel(
            id=str(door.get("id", f"door_{i}")),
            width_m=_float(door.get("width_m")),
            connects=_tuple(door.get("connects")),
            is_egress=bool(door.get("is_egress", False)),
            on_accessible_route=door.get("on_accessible_route") if door.get("on_accessible_route") is not None else None,
        )
        for i, door in enumerate(design.get("doors", []), start=1)
    )
    corridors = tuple(
        CorridorModel(
            id=str(corridor.get("id", f"corridor_{i}")),
            width_m=_float(corridor.get("width_m")),
            dead_end_length_m=_float(corridor.get("dead_end_length_m")),
        )
        for i, corridor in enumerate(design.get("corridors", []), start=1)
    )
    exits = tuple(
        ExitModel(
            id=str(exit_obj.get("id", f"exit_{i}")),
            capacity_people=_int(exit_obj.get("capacity_people")),
            serves=_tuple(exit_obj.get("serves")),
        )
        for i, exit_obj in enumerate(design.get("exits", []), start=1)
    )
    adjacency = tuple(
        EdgeModel(
            source=str(edge.get("from", "")),
            target=str(edge.get("to", "")),
            distance_m=_float(edge.get("distance_m")) or 1.0,
            edge_type=str(edge.get("type", "adjacency")),
            metadata={k: v for k, v in edge.items() if k not in {"from", "to", "distance_m", "type"}},
        )
        for edge in design.get("adjacency", [])
        if edge.get("from") and edge.get("to")
    )
    return DesignModel(
        project=project_model,
        rooms=rooms,
        doors=doors,
        corridors=corridors,
        exits=exits,
        adjacency=adjacency,
        raw=design,
    )


def model_quality_report(model: DesignModel) -> dict[str, Any]:
    """Return typed-model quality diagnostics used by the v0.10 pipeline."""
    known_nodes = model.all_node_ids
    dangling_doors = [door.id for door in model.doors if any(node not in known_nodes for node in door.connects)]
    adjacency_unknown_nodes = [
        {"from": edge.source, "to": edge.target}
        for edge in model.adjacency
        if edge.source not in known_nodes or edge.target not in known_nodes
    ]
    rooms_without_area = [room.id for room in model.rooms if room.area_m2 is None]
    rooms_without_doors = [room.id for room in model.rooms if not room.doors]
    return {
        "typed_model_version": "v0.10",
        "project_name": model.project.name,
        "counts": {
            "rooms": len(model.rooms),
            "doors": len(model.doors),
            "corridors": len(model.corridors),
            "exits": len(model.exits),
            "adjacency_edges": len(model.adjacency),
        },
        "issues": {
            "dangling_doors": dangling_doors,
            "adjacency_unknown_nodes": adjacency_unknown_nodes,
            "rooms_without_area": rooms_without_area,
            "rooms_without_doors": rooms_without_doors,
        },
        "quality_score": _quality_score(dangling_doors, adjacency_unknown_nodes, rooms_without_area, rooms_without_doors),
    }


def _quality_score(*issue_groups: list[Any]) -> float:
    penalty = sum(len(group) for group in issue_groups) * 8
    return round(max(0.0, 100.0 - penalty), 1)
