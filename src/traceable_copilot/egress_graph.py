"""Tiny graph engine for schematic egress checks.

No external dependency is used: this intentionally stays deployable in a simple
student/startup prototype. It converts rooms, corridors, doors, exits, and
optional adjacency edges into weighted graph paths.
"""

from __future__ import annotations

import heapq
from collections import defaultdict
from typing import Any

Graph = dict[str, list[tuple[str, float, dict[str, Any]]]]


def _add_edge(graph: Graph, a: str, b: str, weight: float, meta: dict[str, Any]) -> None:
    graph[a].append((b, weight, meta))
    graph[b].append((a, weight, meta))


def build_egress_graph(design: dict[str, Any]) -> Graph:
    graph: Graph = defaultdict(list)
    for room in design.get("rooms", []):
        if room.get("id"):
            graph[str(room["id"])]
    for corridor in design.get("corridors", []):
        if corridor.get("id"):
            graph[str(corridor["id"])]
    for exit_obj in design.get("exits", []):
        if exit_obj.get("id"):
            graph[str(exit_obj["id"])]

    # If explicit adjacency distances exist, they are a better travel-distance
    # signal than door connectivity. Door edges are used as a fallback only when
    # the design has no adjacency table. This avoids underestimating travel
    # distances by treating every door as a 1 m path.
    if not design.get("adjacency"):
        for door in design.get("doors", []):
            connects = [str(x) for x in door.get("connects", []) if x]
            if len(connects) >= 2:
                weight = float(door.get("travel_length_m", 1.0) or 1.0)
                for i in range(len(connects) - 1):
                    _add_edge(graph, connects[i], connects[i + 1], weight, {"type": "door", "door_id": door.get("id")})

    for edge in design.get("adjacency", []):
        a = edge.get("from")
        b = edge.get("to")
        if a and b:
            distance = float(edge.get("distance_m", 1.0) or 1.0)
            _add_edge(graph, str(a), str(b), distance, {"type": "adjacency", **edge})

    # Optional convenience: an exit can list served nodes directly. Use it as a
    # connectivity fallback only when there is no explicit adjacency table.
    if not design.get("adjacency"):
        for exit_obj in design.get("exits", []):
            exit_id = exit_obj.get("id")
            for node in exit_obj.get("serves", []) or []:
                if exit_id and node:
                    _add_edge(graph, str(node), str(exit_id), float(exit_obj.get("access_distance_m", 1.0) or 1.0), {"type": "exit_serves"})
    return dict(graph)


def shortest_path(graph: Graph, start: str, goals: set[str]) -> dict[str, Any] | None:
    if start not in graph:
        return None
    heap: list[tuple[float, str, list[str]]] = [(0.0, start, [start])]
    visited: set[str] = set()
    while heap:
        dist, node, path = heapq.heappop(heap)
        if node in visited:
            continue
        visited.add(node)
        if node in goals:
            return {"distance_m": round(dist, 3), "path": path, "to_exit": node}
        for nxt, weight, _meta in graph.get(node, []):
            if nxt not in visited:
                heapq.heappush(heap, (dist + float(weight), nxt, path + [nxt]))
    return None


def occupied_room_ids(design: dict[str, Any]) -> list[str]:
    excluded = {"storage", "shaft", "void", "service", "mechanical"}
    ids: list[str] = []
    for room in design.get("rooms", []):
        if str(room.get("use", "")).lower() not in excluded and room.get("id"):
            ids.append(str(room["id"]))
    return ids
