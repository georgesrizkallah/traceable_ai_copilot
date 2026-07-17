"""Export demo rule metadata to an IDS-inspired XML draft.

This is not a full buildingSMART IDS authoring tool. It is an incubator-ready
proof point: rules can be represented as structured, machine-checkable
requirements rather than only as prompt text.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET


def rules_to_ids_like_xml(rules: list[dict[str, Any]], out_path: str | Path) -> Path:
    root = ET.Element("idsDraft", attrib={"name": "TraceableAICopilotDemoRules", "version": "0.2"})
    specs = ET.SubElement(root, "specifications")
    for rule in rules:
        spec = ET.SubElement(specs, "specification", attrib={
            "identifier": str(rule.get("rule_id")),
            "name": str(rule.get("name")),
            "ifcVersion": "IFC4",
        })
        ET.SubElement(spec, "purpose").text = str(rule.get("rationale", ""))
        applicability = ET.SubElement(spec, "applicability")
        for key, value in (rule.get("applies_to") or {}).items():
            ET.SubElement(applicability, "facet", attrib={"name": str(key), "value": str(value)})
        requirements = ET.SubElement(spec, "requirements")
        ET.SubElement(requirements, "property", attrib={
            "checkType": str(rule.get("check_type")),
            "operator": str(rule.get("operator", ">=")),
            "value": str(rule.get("threshold", "")),
            "unit": str(rule.get("unit", "")),
            "clauseReference": str(rule.get("clause_reference", "")),
        })
    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return path
