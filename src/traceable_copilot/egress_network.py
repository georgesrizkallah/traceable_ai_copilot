"""Advanced deterministic egress-network diagnostics for v0.10.

The existing rule engine checks shortest paths.  This module adds engineering
caliber diagnostics: all exit paths, bottleneck door widths, articulation-point
style single points of failure, component reachability, and redundancy scoring.
"""

from __future__ import annotations

import heapq
from collections import defaultdict
from typing import Any

from .domain import DesignModel, bind_design_model

WeightedGraph = dict[str, list[tuple[str, float, dict[str, Any]]]]


def build_weighted_network(design: dict[str, Any] | DesignModel) -> WeightedGraph:
    model = design if isinstance(design, DesignModel) else bind_design_model(design)
    graph: WeightedGraph = defaultdict(list)
    for node in model.all_node_ids:
        graph[node]
    door_width_by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    for door in model.doors:
        if len(door.connects) >= 2:
            for a, b in zip(door.connects, door.connects[1:]):
                key = tuple(sorted((a, b)))
                door_width_by_pair[key] = {"door_id": door.id, "door_width_m": door.width_m, "is_egress": door.is_egress}
    for edge in model.adjacency:
        key = tuple(sorted((edge.source, edge.target)))
        metadata = {"type": edge.edge_type, **edge.metadata, **door_width_by_pair.get(key, {})}
        _add_edge(graph, edge.source, edge.target, edge.distance_m, metadata)
    if not model.adjacency:
        for door in model.doors:
            if len(door.connects) >= 2:
                for a, b in zip(door.connects, door.connects[1:]):
                    _add_edge(graph, a, b, 1.0, {"type": "door", "door_id": door.id, "door_width_m": door.width_m, "is_egress": door.is_egress})
    return dict(graph)


def _add_edge(graph: WeightedGraph, a: str, b: str, weight: float, meta: dict[str, Any]) -> None:
    graph[a].append((b, float(weight), meta))
    graph[b].append((a, float(weight), meta))


def dijkstra_paths_to_all_exits(graph: WeightedGraph, start: str, exits: set[str]) -> list[dict[str, Any]]:
    if start not in graph:
        return []
    heap: list[tuple[float, str, list[str], list[dict[str, Any]]]] = [(0.0, start, [start], [])]
    best: dict[str, float] = {}
    found: list[dict[str, Any]] = []
    while heap and len(found) < len(exits):
        dist, node, path, edge_meta = heapq.heappop(heap)
        if node in best and dist > best[node]:
            continue
        best[node] = dist
        if node in exits and node != start:
            widths = [m.get("door_width_m") for m in edge_meta if m.get("door_width_m") is not None]
            found.append({
                "to_exit": node,
                "distance_m": round(dist, 3),
                "path": path,
                "edge_count": max(0, len(path) - 1),
                "bottleneck_door_width_m": min(widths) if widths else None,
            })
            continue
        for nxt, weight, meta in graph.get(node, []):
            new_dist = dist + float(weight)
            if nxt not in best or new_dist < best[nxt]:
                heapq.heappush(heap, (new_dist, nxt, path + [nxt], edge_meta + [meta]))
    found.sort(key=lambda p: p["distance_m"])
    return found


def connected_components(graph: WeightedGraph) -> list[list[str]]:
    unseen = set(graph)
    comps: list[list[str]] = []
    while unseen:
        root = unseen.pop()
        stack = [root]
        comp = [root]
        while stack:
            node = stack.pop()
            for nxt, _w, _m in graph.get(node, []):
                if nxt in unseen:
                    unseen.remove(nxt)
                    stack.append(nxt)
                    comp.append(nxt)
        comps.append(sorted(comp))
    return sorted(comps, key=lambda c: (-len(c), c[0]))


def articulation_points(graph: WeightedGraph) -> list[str]:
    """Tarjan articulation points for undirected egress graph."""
    time = 0
    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    parent: dict[str, str | None] = {}
    points: set[str] = set()

    def dfs(u: str) -> None:
        nonlocal time
        children = 0
        disc[u] = low[u] = time
        time += 1
        for v, _w, _m in graph.get(u, []):
            if v not in disc:
                parent[v] = u
                children += 1
                dfs(v)
                low[u] = min(low[u], low[v])
                if parent.get(u) is None and children > 1:
                    points.add(u)
                if parent.get(u) is not None and low[v] >= disc[u]:
                    points.add(u)
            elif v != parent.get(u):
                low[u] = min(low[u], disc[v])

    for node in graph:
        if node not in disc:
            parent[node] = None
            dfs(node)
    return sorted(points)


def diagnose_egress_network(design: dict[str, Any]) -> dict[str, Any]:
    model = bind_design_model(design)
    graph = build_weighted_network(model)
    components = connected_components(graph)
    exits = model.exit_ids
    occupied_rooms = [room.id for room in model.rooms if room.use.lower() not in {"storage", "shaft", "void", "service", "mechanical"}]
    room_paths = {room_id: dijkstra_paths_to_all_exits(graph, room_id, exits) for room_id in occupied_rooms}
    unreachable_rooms = [room_id for room_id, paths in room_paths.items() if not paths]
    single_exit_rooms = [room_id for room_id, paths in room_paths.items() if len(paths) == 1]
    worst_distance = max((paths[0]["distance_m"] for paths in room_paths.values() if paths), default=0.0)
    articulation = articulation_points(graph)
    redundancy_penalty = len(unreachable_rooms) * 30 + len(single_exit_rooms) * 8 + len([p for p in articulation if p not in exits]) * 4
    redundancy_score = round(max(0.0, 100.0 - redundancy_penalty), 1)
    return {
        "network_engine": "v0.10-deterministic-egress-diagnostics",
        "node_count": len(graph),
        "edge_count": sum(len(edges) for edges in graph.values()) // 2,
        "component_count": len(components),
        "components": components,
        "exit_ids": sorted(exits),
        "occupied_room_count": len(occupied_rooms),
        "room_exit_paths": room_paths,
        "unreachable_rooms": unreachable_rooms,
        "single_exit_rooms": single_exit_rooms,
        "articulation_points": articulation,
        "worst_shortest_exit_distance_m": round(worst_distance, 3),
        "redundancy_score": redundancy_score,
    }
