"""v0.12 IFC/BIM GUID traceability simulation.

Real IFC files are not required for this prototype. This module creates stable
pseudo-IFC GUID bindings for JSON elements and verifies that review findings can
round-trip back to source model element identifiers.
"""

from __future__ import annotations

from typing import Any

from .review_cache import stable_hash


def pseudo_ifc_guid(project_key: str, element_type: str, element_id: str) -> str:
    digest = stable_hash({"project": project_key, "type": element_type, "id": element_id})
    return f"IFC-{digest[:8]}-{digest[8:12]}-{digest[12:16]}-{digest[16:24]}".upper()


def build_guid_map(design: dict[str, Any]) -> dict[str, Any]:
    project_key = str(design.get("project", {}).get("name") or design.get("project", {}).get("building_type") or "project")
    bindings = []
    for element_type, collection_name in (("room", "rooms"), ("door", "doors"), ("corridor", "corridors"), ("exit", "exits")):
        for element in design.get(collection_name, []) or []:
            element_id = str(element.get("id", "unknown"))
            bindings.append({
                "element_type": element_type,
                "element_id": element_id,
                "ifc_guid": element.get("ifc_guid") or pseudo_ifc_guid(project_key, element_type, element_id),
                "source": "explicit_ifc_guid" if element.get("ifc_guid") else "deterministic_pseudo_guid",
            })
    return {
        "artifact": "ifc_guid_map_v12",
        "project_key": project_key,
        "binding_count": len(bindings),
        "bindings": bindings,
        "status": "guid_bindings_ready" if bindings else "no_bindings",
    }


def audit_finding_guid_roundtrip(result: dict[str, Any], guid_map: dict[str, Any]) -> dict[str, Any]:
    index = {(b["element_type"], b["element_id"]): b["ifc_guid"] for b in guid_map.get("bindings", [])}
    audited = []
    missing = []
    for finding in result.get("findings", []) or []:
        element = finding.get("element") or {}
        key = (str(finding.get("element_type") or element.get("type")), str(finding.get("element_id") or element.get("id")))
        guid = index.get(key)
        item = {
            "finding_id": finding.get("finding_id"),
            "element_type": key[0],
            "element_id": key[1],
            "ifc_guid": guid,
            "roundtrip_ok": bool(guid),
        }
        audited.append(item)
        if not guid and key[0] not in {"project", "rule", "egress_system"}:
            missing.append(item)
    coverage = round((len(audited) - len(missing)) / max(1, len(audited)), 3)
    return {
        "artifact": "finding_guid_roundtrip_v12",
        "finding_count": len(audited),
        "roundtrip_coverage": coverage,
        "missing_count": len(missing),
        "missing": missing[:10],
        "sample_audit": audited[:15],
        "status": "guid_roundtrip_ready" if coverage >= 0.85 else "guid_mapping_needs_work",
    }


def build_guid_traceability_audit(design: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    guid_map = build_guid_map(design)
    roundtrip = audit_finding_guid_roundtrip(result, guid_map)
    return {
        "artifact": "guid_traceability_audit_v12",
        "guid_map": guid_map,
        "finding_roundtrip": roundtrip,
        "status": "bim_traceability_ready" if roundtrip.get("status") == "guid_roundtrip_ready" else "bim_traceability_partial",
    }
