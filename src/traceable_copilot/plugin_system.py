"""Minimal plug-in framework for deterministic checks.

The goal is not to replace the existing rule engine.  It is to show how the
project can scale from hard-coded checks to registered compliance modules with
metadata, versioning, required inputs, and deterministic output contracts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

CheckFunction = Callable[[dict[str, Any], dict[str, Any]], list[dict[str, Any]]]


@dataclass(frozen=True)
class CheckPlugin:
    plugin_id: str
    version: str
    description: str
    required_fields: tuple[str, ...]
    check_types: tuple[str, ...]
    run: CheckFunction
    deterministic: bool = True
    owner: str = "core"


@dataclass
class PluginRegistry:
    plugins: dict[str, CheckPlugin] = field(default_factory=dict)

    def register(self, plugin: CheckPlugin) -> None:
        if plugin.plugin_id in self.plugins:
            raise ValueError(f"Duplicate plugin_id: {plugin.plugin_id}")
        self.plugins[plugin.plugin_id] = plugin

    def manifest(self) -> dict[str, Any]:
        plugins = [
            {
                "plugin_id": p.plugin_id,
                "version": p.version,
                "description": p.description,
                "required_fields": list(p.required_fields),
                "check_types": list(p.check_types),
                "deterministic": p.deterministic,
                "owner": p.owner,
            }
            for p in self.plugins.values()
        ]
        return {
            "registry_version": "v0.10-plugin-registry",
            "plugin_count": len(plugins),
            "plugins": sorted(plugins, key=lambda p: p["plugin_id"]),
            "all_check_types": sorted({ct for p in self.plugins.values() for ct in p.check_types}),
        }


def build_default_registry() -> PluginRegistry:
    registry = PluginRegistry()
    registry.register(CheckPlugin(
        plugin_id="core.dimension_checks",
        version="0.10.0",
        description="Room, door, and corridor dimensional threshold checks.",
        required_fields=("rooms", "doors", "corridors"),
        check_types=("min_room_area", "min_room_width", "min_door_width", "min_corridor_width"),
        run=_noop,
    ))
    registry.register(CheckPlugin(
        plugin_id="core.egress_graph_checks",
        version="0.10.0",
        description="Graph-based egress distance, reachability, capacity, and redundancy checks.",
        required_fields=("rooms", "doors", "exits", "adjacency"),
        check_types=("max_computed_travel_distance", "min_exit_count_by_occupancy", "min_egress_capacity"),
        run=_noop,
    ))
    registry.register(CheckPlugin(
        plugin_id="core.metadata_quality_checks",
        version="0.10.0",
        description="Project, room, use-classification, accessibility, and fire-rating completeness checks.",
        required_fields=("project", "rooms"),
        check_types=("required_project_fields", "required_room_fields", "unknown_room_use", "fire_rating_presence", "accessible_door_width"),
        run=_noop,
    ))
    registry.register(CheckPlugin(
        plugin_id="experimental.policy_vm",
        version="0.10.0",
        description="Safe expression VM for future compliance-as-code rules.",
        required_fields=("policy_context",),
        check_types=("policy_expression"),
        run=_noop,
        owner="experimental",
    ))
    return registry


def _noop(_design: dict[str, Any], _rule: dict[str, Any]) -> list[dict[str, Any]]:
    return []


def build_execution_dag(registry: PluginRegistry | None = None) -> dict[str, Any]:
    registry = registry or build_default_registry()
    stages = [
        {"stage": "01_intake_validation", "depends_on": [], "plugins": ["core.metadata_quality_checks"]},
        {"stage": "02_semantic_normalization", "depends_on": ["01_intake_validation"], "plugins": ["experimental.policy_vm"]},
        {"stage": "03_geometry_and_graph", "depends_on": ["02_semantic_normalization"], "plugins": ["core.dimension_checks", "core.egress_graph_checks"]},
        {"stage": "04_risk_scoring_and_trace", "depends_on": ["03_geometry_and_graph"], "plugins": []},
        {"stage": "05_exports_and_feedback", "depends_on": ["04_risk_scoring_and_trace"], "plugins": []},
    ]
    return {
        "dag_version": "v0.10-review-execution-dag",
        "stage_count": len(stages),
        "stages": stages,
        "registered_plugins": sorted(registry.plugins),
    }
