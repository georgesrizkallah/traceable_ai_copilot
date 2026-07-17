"""Integration blueprint for BIM/CDE/issue-tracker ecosystems."""

from __future__ import annotations

from typing import Any


def build_integration_manifest() -> dict[str, Any]:
    return {
        "integration_version": "platform-integrations-v0.6",
        "input_connectors": [
            {"name": "IFC Upload", "status": "prototype_stub", "data": ["IfcSpace", "IfcDoor", "IfcBuildingStorey", "property_sets"]},
            {"name": "JSON Design Case", "status": "implemented", "data": ["rooms", "doors", "corridors", "exits", "setbacks"]},
            {"name": "Revit Add-in", "status": "roadmap", "data": ["room schedule", "door schedule", "egress annotations"]},
            {"name": "CDE Connector", "status": "roadmap", "data": ["model revision", "discipline package", "review status"]},
        ],
        "output_connectors": [
            {"name": "Markdown/HTML/PDF-style report", "status": "implemented"},
            {"name": "JSON API", "status": "implemented"},
            {"name": "Issue tickets CSV", "status": "implemented"},
            {"name": "SARIF-like export", "status": "implemented"},
            {"name": "BCF issue export", "status": "roadmap", "why": "BIM issue exchange workflow"},
        ],
        "enterprise_controls": [
            "tenant-scoped rulepacks",
            "model revision hashing",
            "review manifests",
            "human waiver register",
            "audit-log retention",
            "role-based approval workflow",
        ],
    }
