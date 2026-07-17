"""Professional AEC interoperability layer — BCF, IFC, IDS-like
requirements, and adapter contracts for the tools reviews actually live in.

Honesty scope, stated up front:

* **BCF export is real**: findings become a BCF 2.1 ZIP (topics with
  markup.bcf XML, deterministic topic GUIDs derived from finding identity,
  a minimal viewpoint carrying the source element's IFC GUID where one
  exists). BCF comment import parses the same structure back.
* **IFC linkage is real**: the existing extractor already uses ``GlobalId``
  as the element identity, so IFC GUIDs persist into findings by
  construction; this module adds the property-completeness report,
  per-entity extraction confidence, and the GUID-linked findings export.
* **IDS-like requirements are labelled "IDS-like"**: JSON-declared
  information requirements validated against the extracted design. This is
  not a claim of buildingSMART IDS 1.0 XML conformance — the requirement
  semantics (entity → required properties → severity) follow the IDS idea,
  and a missing required property becomes a missing-information finding.
* **Speckle / Revit / Autodesk Platform Services connectors are CONTRACTS
  with working local mocks.** No network call exists in this module. Live
  mode raises with the documented production requirements (auth flow,
  scopes, data mapping) instead of pretending. Faking a live integration
  would be worse than not having one.
* **Structural and civil adapters are neutral file contracts**: an
  ETABS/SAP2000/Robot-style member-force schedule imports from CSV/JSON
  into member actions; a swept-path result imports as structured evidence
  for the transportation screen, which — by that module's standing
  boundary — never auto-passes compliance.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

_ROOT = Path(__file__).resolve().parents[2]

_BCF_NS_UUID = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")


def _fkey(f: dict[str, Any]) -> str:
    return f"{f.get('rule_id')}@{(f.get('element') or {}).get('id', '?')}"


def _looks_like_ifc_guid(s: Any) -> bool:
    t = str(s or "")
    return len(t) == 22 and all(c.isalnum() or c in "_$" for c in t)


# ================================================================== BCF
def export_bcf(review: dict[str, Any], out_path: str | Path,
               statuses: tuple[str, ...] = ("fail", "warning", "info")
               ) -> dict[str, Any]:
    """Findings → BCF 2.1 ZIP. Topic GUIDs are uuid5 of the finding key —
    deterministic, so re-export preserves issue identity across tools."""
    findings = [f for f in review.get("findings") or []
                if f.get("status") in statuses]
    out = Path(out_path)
    topics = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bcf.version",
                   '<?xml version="1.0" encoding="UTF-8"?>\n'
                   '<Version VersionId="2.1"><DetailedVersion>2.1'
                   '</DetailedVersion></Version>')
        for f in findings:
            key = _fkey(f)
            guid = str(uuid.uuid5(_BCF_NS_UUID, key))
            sev = str(f.get("severity", "Medium"))
            disc = str(f.get("discipline", "general"))
            status = str(f.get("current_review_status", "open"))
            elem = (f.get("element") or {})
            desc_parts = [str((f.get("explanation") or {})
                              .get("answer", "")).strip()]
            if f.get("clause_reference"):
                desc_parts.append(f"Clause: {f['clause_reference']}")
            desc_parts.append(f"Source element: {elem.get('type')} "
                              f"{elem.get('id')}")
            assumptions = f.get("assumption_ids") or []
            if assumptions:
                desc_parts.append("Assumptions: " + ", ".join(
                    map(str, assumptions)))
            comments_xml = ""
            for i, h in enumerate(f.get("decision_history") or []):
                cguid = str(uuid.uuid5(_BCF_NS_UUID, f"{key}#c{i}"))
                comments_xml += (
                    f'<Comment Guid="{cguid}">'
                    f'<Comment>{escape(str(h.get("comment") or ""))}'
                    f' [{escape(str(h.get("previous_status")))} → '
                    f'{escape(str(h.get("new_status")))}]</Comment>'
                    f'<Author>{escape(str(h.get("reviewer") or ""))}'
                    f'</Author></Comment>')
            markup = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<Markup><Topic Guid="{guid}" TopicType="Issue" '
                f'TopicStatus="{escape(status)}">'
                f'<Title>{escape(f.get("rule_id", ""))} — '
                f'{escape(str(elem.get("id")))}</Title>'
                f'<Priority>{escape(sev)}</Priority>'
                f'<Labels>{escape(disc)}</Labels>'
                f'<Description>{escape(" | ".join(p for p in desc_parts if p))}'
                f'</Description></Topic>{comments_xml}'
                f'<Viewpoints Guid="{str(uuid.uuid5(_BCF_NS_UUID, key + "#vp"))}">'
                f'<Viewpoint>viewpoint.bcfv</Viewpoint>'
                f'</Viewpoints></Markup>')
            component = (f'<Component IfcGuid="{escape(str(elem.get("id")))}"'
                         f'/>' if _looks_like_ifc_guid(elem.get("id"))
                         else "")
            viewpoint = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<VisualizationInfo Guid='
                f'"{str(uuid.uuid5(_BCF_NS_UUID, key + "#vp"))}">'
                f'<Components><Selection>{component}</Selection>'
                f'</Components></VisualizationInfo>')
            z.writestr(f"{guid}/markup.bcf", markup)
            z.writestr(f"{guid}/viewpoint.bcfv", viewpoint)
            topics.append({"guid": guid, "finding": key})
    return {"path": str(out), "topics": len(topics), "index": topics,
            "note": "viewpoint carries the source IFC GUID where the "
                    "element identity is an IFC GlobalId; camera data is a "
                    "placeholder by design"}


def import_bcf_comments(path: str | Path) -> list[dict[str, Any]]:
    out = []
    with zipfile.ZipFile(str(path)) as z:
        for name in sorted(z.namelist()):
            if not name.endswith("markup.bcf"):
                continue
            root = ET.fromstring(z.read(name))
            topic = root.find("Topic")
            comments = [{"comment": (c.findtext("Comment") or "").strip(),
                         "author": (c.findtext("Author") or "").strip()}
                        for c in root.findall("Comment")]
            out.append({"topic_guid": topic.get("Guid") if topic is not None
                        else None,
                        "title": topic.findtext("Title")
                        if topic is not None else None,
                        "status": topic.get("TopicStatus")
                        if topic is not None else None,
                        "comments": comments})
    return out


# ================================================================== IFC
_EXTRACTED_IFC_CLASSES = {"IfcSpace": "medium", "IfcDoor": "medium",
                          "IfcWall": "low", "IfcSlab": "low",
                          "IfcBeam": "low", "IfcColumn": "low"}


def ifc_property_report(path: str | Path) -> dict[str, Any]:
    """Per-entity inventory: counts, GlobalId presence, property sets, and
    the extraction confidence this platform's extractor assigns to each
    class (classes it does not extract are said so, not guessed)."""
    import ifcopenshell
    import ifcopenshell.util.element as uel
    model = ifcopenshell.open(str(path))
    by_class: dict[str, dict[str, Any]] = {}
    for ent in model.by_type("IfcProduct"):
        cls = ent.is_a()
        rec = by_class.setdefault(cls, {"count": 0, "with_global_id": 0,
                                        "psets": set()})
        rec["count"] += 1
        if getattr(ent, "GlobalId", None):
            rec["with_global_id"] += 1
        try:
            rec["psets"] |= set((uel.get_psets(ent) or {}).keys())
        except Exception:
            pass
    report = {}
    for cls, rec in sorted(by_class.items()):
        report[cls] = {
            "count": rec["count"],
            "with_global_id": rec["with_global_id"],
            "property_sets": sorted(rec["psets"]),
            "extraction_confidence": _EXTRACTED_IFC_CLASSES.get(
                cls, "not_extracted"),
        }
    return {"source": str(path), "classes": report,
            "note": "extraction_confidence 'not_extracted' means this "
                    "platform's extractor does not read that class — an "
                    "honest gap, not a low score"}


def export_ifc_linked_findings(review: dict[str, Any]) -> dict[str, Any]:
    design = review.get("design") or {}
    # build an id → GlobalId map from every element collection that carries
    # one (the extractor preserves GlobalId as a companion field)
    guid_by_id: dict[str, str] = {}
    for coll in ("rooms", "doors", "members", "steel_members", "walls",
                 "foundations", "slabs"):
        for obj in design.get(coll) or []:
            g = obj.get("ifc_global_id")
            if g:
                guid_by_id[str(obj.get("id"))] = str(g)
    rows = []
    for f in review.get("findings") or []:
        eid = (f.get("element") or {}).get("id")
        guid = (str(eid) if _looks_like_ifc_guid(eid)
                else guid_by_id.get(str(eid)))
        rows.append({"finding": _fkey(f),
                     "ifc_global_id": guid,
                     "rule_id": f.get("rule_id"),
                     "status": f.get("status"),
                     "severity": f.get("severity"),
                     "clause_reference": f.get("clause_reference"),
                     "review_status": f.get("current_review_status")})
    linked = sum(1 for r in rows if r["ifc_global_id"])
    return {"findings": rows, "ifc_linked": linked, "total": len(rows),
            "identity_note": "element identity IS the IFC GlobalId for "
                             "IFC-ingested designs — persistence by "
                             "construction, not by mapping table"}


# ============================================== IDS-like requirements
DEFAULT_INFORMATION_REQUIREMENTS: list[dict[str, Any]] = [
    {"applies_to": "doors", "property": "width_m", "severity": "Medium",
     "why": "egress width checks are blocked without it"},
    {"applies_to": "doors", "property": "is_egress", "severity": "Low",
     "why": "egress population cannot be established"},
    {"applies_to": "rooms", "property": "area_m2", "severity": "Medium",
     "why": "habitable-area checks are blocked without it"},
    {"applies_to": "rooms", "property": "use", "severity": "Low",
     "why": "occupancy-dependent rules cannot classify the space"},
    {"applies_to": "steel_members", "property": "section",
     "severity": "High", "why": "no member check can run without a section"},
    {"applies_to": "steel_members", "property": "actions",
     "severity": "High", "why": "capacity checks need design actions"},
    {"applies_to": "foundations", "property": "soil",
     "severity": "High", "why": "bearing checks need soil parameters"},
]


def validate_information_requirements(
        design: dict[str, Any],
        requirements: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """IDS-like validation: every declared requirement whose property is
    absent on an instance becomes a missing-information finding. This is
    requirement semantics in the IDS spirit — not buildingSMART IDS XML
    conformance, and it says so on the finding."""
    reqs = requirements if requirements is not None \
        else DEFAULT_INFORMATION_REQUIREMENTS
    findings = []
    n = 0
    for req in reqs:
        coll = req["applies_to"]
        for obj in design.get(coll) or []:
            v = obj.get(req["property"])
            if v not in (None, "", [], {}):
                continue
            n += 1
            findings.append({
                "finding_id": f"IDS-{n:03d}",
                "rule_id": f"IDS-REQ-{coll.upper()}-"
                           f"{req['property'].upper()}",
                "discipline": "drawing_extraction",
                "element": {"id": str(obj.get("id", "?")),
                            "type": coll[:-1] if coll.endswith("s")
                            else coll},
                "status": "info",
                "finding_type": "missing_information",
                "severity": req["severity"],
                "human_reviewer_required": True,
                "clause_reference": None,
                "missing_inputs": [req["property"]],
                "explanation": {"answer":
                    f"Information requirement (IDS-like, not buildingSMART "
                    f"IDS conformance): {coll[:-1]} "
                    f"{obj.get('id')} lacks required property "
                    f"'{req['property']}' — {req['why']}."},
                "recommended_action": f"Provide '{req['property']}' for "
                                      f"{coll[:-1]} {obj.get('id')}.",
            })
    return findings


# ====================================== connector contracts + local mocks
CONNECTOR_REQUIREMENTS: dict[str, dict[str, Any]] = {
    "speckle": {
        "auth": "personal access token or app OAuth against a Speckle "
                "server; scopes streams:read, streams:write",
        "mapping": "finding → comment object attached to the Speckle "
                   "objectId resolved from the IFC GlobalId via the "
                   "commit's id map; severity → comment priority tag",
        "transport": "GraphQL over HTTPS to the configured server URL",
    },
    "revit": {
        "auth": "runs inside Revit as an add-in (no web auth); "
                "or Design Automation for Revit via APS 2-legged OAuth",
        "mapping": "finding → Revit element by IFC GUID → UniqueId "
                   "translation (IfcGUID shared parameter), issue markup "
                   "as a Generic Annotation or BCF via a coordination tool",
        "transport": "Revit API in-process; no direct network contract",
    },
    "autodesk_platform_services": {
        "auth": "3-legged OAuth 2.0 (data:read data:write account:read); "
                "issues require an ACC project and the Issues API v1",
        "mapping": "finding → ACC Issue {title, description, status, "
                   "linkedDocuments[urn], customAttributes[severity, "
                   "discipline, rule_id]}",
        "transport": "REST over HTTPS, region-pinned base URL",
    },
}


class MockConnector:
    """Working local mock honouring the connector contract: push issues,
    pull comments, round-trip identity preserved. Live mode is refused with
    the documented production requirements — nothing here fakes a network."""

    def __init__(self, name: str, mode: str = "mock") -> None:
        if name not in CONNECTOR_REQUIREMENTS:
            raise ValueError(f"unknown connector {name!r}")
        if mode != "mock":
            raise NotImplementedError(
                f"live {name} integration is not implemented — production "
                f"requirements: {CONNECTOR_REQUIREMENTS[name]}")
        self.name = name
        self._store: dict[str, dict[str, Any]] = {}
        self._comments: dict[str, list[dict[str, Any]]] = {}

    def status(self) -> dict[str, Any]:
        return {"connector": self.name, "mode": "mock", "available": True,
                "issues_held": len(self._store),
                "production_requirements":
                    CONNECTOR_REQUIREMENTS[self.name]}

    def push_issues(self, issues: list[dict[str, Any]]
                    ) -> list[dict[str, Any]]:
        receipts = []
        for i in issues:
            iid = i.get("id") or str(uuid.uuid5(
                _BCF_NS_UUID, json.dumps(i, sort_keys=True, default=str)))
            self._store[iid] = {**i, "id": iid}
            receipts.append({"id": iid, "accepted": True})
        return receipts

    def pull_issues(self) -> list[dict[str, Any]]:
        return [self._store[k] for k in sorted(self._store)]

    def add_comment(self, issue_id: str, author: str, text: str) -> None:
        self._comments.setdefault(issue_id, []).append(
            {"author": author, "text": text})

    def pull_comments(self, issue_id: str) -> list[dict[str, Any]]:
        return list(self._comments.get(issue_id, []))


# ======================================= structural analysis adapters
ANALYSIS_TEMPLATE_COLUMNS = ["member_id", "section", "grade", "L_mm",
                             "laterally_restrained", "Med_kNm", "Ved_kN",
                             "Ned_kN"]


def required_analysis_data_template() -> str:
    """The neutral schedule this platform can consume — export it, fill it
    from ETABS/SAP2000/Robot/SAFE, import it back."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(ANALYSIS_TEMPLATE_COLUMNS)
    w.writerow(["SB1", "IPE300", "S355", "6000", "true", "100.0", "80.0",
                "0.0"])
    return buf.getvalue()


def import_member_forces(source: str | Path,
                         design: dict[str, Any]) -> dict[str, Any]:
    """CSV/JSON member forces → member actions on the design. Matches by
    member_id; unmatched rows are reported, never silently dropped, and no
    member is invented for a row without a match."""
    p = Path(str(source))
    rows: list[dict[str, Any]]
    if p.exists() and p.suffix.lower() == ".json":
        rows = json.loads(p.read_text())
    elif p.exists():
        rows = list(csv.DictReader(p.read_text().splitlines()))
    else:
        rows = list(csv.DictReader(str(source).splitlines()))
    members = {str(m.get("id")): m
               for m in design.get("steel_members") or []}
    matched, unmatched = [], []
    for r in rows:
        mid = str(r.get("member_id", "")).strip()
        m = members.get(mid)
        if not m:
            unmatched.append(mid or "<blank>")
            continue
        acts = m.setdefault("actions", {})
        for k in ("Med_kNm", "Ved_kN", "Ned_kN"):
            if r.get(k) not in (None, ""):
                acts[k] = float(r[k])
        for k, cast in (("section", str), ("grade", str),
                        ("L_mm", float)):
            if r.get(k) not in (None, ""):
                m[k] = cast(r[k])
        if str(r.get("laterally_restrained", "")).strip().lower() \
                in ("true", "1", "yes"):
            m["laterally_restrained"] = True
        elif str(r.get("laterally_restrained", "")).strip().lower() \
                in ("false", "0", "no"):
            m["laterally_restrained"] = False
        m.setdefault("provenance", {})["actions_source"] = \
            "imported analysis schedule"
        matched.append(mid)
    return {"matched": sorted(matched), "unmatched": sorted(set(unmatched)),
            "note": "unmatched schedule rows are reported, not invented "
                    "into the model"}


# ============================================ civil / transport adapters
CIVIL_GEOMETRY_COLUMNS = ["alignment_id", "station_m", "x", "y",
                          "radius_m", "grade_pct"]


def civil_geometry_schema() -> dict[str, Any]:
    return {"format": "CSV", "columns": CIVIL_GEOMETRY_COLUMNS,
            "units": {"station_m": "m", "x": "m", "y": "m",
                      "radius_m": "m", "grade_pct": "%"},
            "note": "neutral Civil 3D-style alignment export; consumed as "
                    "declared transport geometry, never as verified design"}


def import_swept_path(source: str | Path,
                      transport_data: dict[str, Any]) -> dict[str, Any]:
    """Swept-path tool results → structured evidence on transport_data.
    By the transportation module's standing boundary, imported evidence is
    recorded and screened — it never auto-passes compliance."""
    p = Path(str(source))
    if p.exists() and p.suffix.lower() == ".json":
        rows = json.loads(p.read_text())
    elif p.exists():
        rows = list(csv.DictReader(p.read_text().splitlines()))
    else:
        rows = list(csv.DictReader(str(source).splitlines()))
    results = []
    for r in rows:
        results.append({
            "vehicle": str(r.get("vehicle", "")),
            "path_id": str(r.get("path_id", "")),
            "clearance_min_m": float(r["clearance_min_m"])
            if r.get("clearance_min_m") not in (None, "") else None,
            "tool_verdict": str(r.get("tool_verdict", "")),
            "source": "imported swept-path result — third-party tool "
                      "output recorded as evidence, not verified here"})
    transport_data.setdefault("swept_path_results", []).extend(results)
    return {"imported": len(results),
            "boundary": "evidence recorded for the transportation screen; "
                        "screening findings remain requires_review — a tool "
                        "verdict is an input, not a compliance outcome"}
