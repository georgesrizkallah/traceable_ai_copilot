"""Interoperability: BCF export carries all required issue metadata, IFC
GUIDs persist into findings, IDS-like requirements emit missing-information
findings, the mock connector round-trips issue identity, and a structural
force CSV populates member actions. Live integrations are refused, never
faked."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from src.traceable_copilot import interop
from src.traceable_copilot.engine_service import review_drawing

ROOT = Path(__file__).resolve().parents[1]
IFC = ROOT / "data" / "structural" / "water_tank_bim.ifc"


def _review(tmp_path):
    d = {"project": {"name": "interop"},
         "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0,
                    "width_m": 5.0, "length_m": 8.0, "doors": ["D1"]}],
         "doors": [{"id": "D1", "width_m": 0.7,
                    "connects": ["R1", "outside"], "is_egress": True}]}
    p = tmp_path / "d.json"
    p.write_text(json.dumps(d))
    return review_drawing(str(p), explainer_backend="deterministic")


def test_bcf_export_contains_all_required_issue_metadata(tmp_path):
    r = _review(tmp_path)
    out = tmp_path / "issues.bcfzip"
    res = interop.export_bcf(r, out)
    assert res["topics"] >= 1 and out.exists()
    with zipfile.ZipFile(out) as z:
        assert "bcf.version" in z.namelist()
        markups = [n for n in z.namelist() if n.endswith("markup.bcf")]
        assert markups
        root = ET.fromstring(z.read(markups[0]))
        topic = root.find("Topic")
        assert topic.get("Guid") and topic.get("TopicStatus")
        for tag in ("Title", "Priority", "Labels", "Description"):
            assert topic.findtext(tag) is not None and \
                topic.findtext(tag) != "", tag
        # viewpoint file present and referenced
        assert root.find("Viewpoints") is not None
        assert any(n.endswith("viewpoint.bcfv") for n in z.namelist())
    # deterministic topic identity: re-export yields the same GUIDs
    res2 = interop.export_bcf(r, tmp_path / "issues2.bcfzip")
    assert [t["guid"] for t in res["index"]] == \
        [t["guid"] for t in res2["index"]]


def test_bcf_comments_round_trip_carries_review_history(tmp_path):
    r = _review(tmp_path)
    # attach a decision so a comment is emitted
    f = next(x for x in r["findings"] if x["rule_id"] == "EG-R001")
    f["decision_history"] = [{"reviewer": "G. Rizkallah",
                              "previous_status": "open",
                              "new_status": "confirmed",
                              "comment": "verified on site"}]
    out = tmp_path / "withcomments.bcfzip"
    interop.export_bcf(r, out)
    imported = interop.import_bcf_comments(out)
    target = next(t for t in imported if "EG-R001" in (t["title"] or ""))
    assert any("verified on site" in c["comment"]
               and c["author"] == "G. Rizkallah"
               for c in target["comments"])


@pytest.mark.slow
def test_ifc_guids_persist_into_findings():
    if not IFC.exists():
        pytest.skip("demo IFC not present")
    r = review_drawing(str(IFC), explainer_backend="deterministic")
    linked = interop.export_ifc_linked_findings(r)
    # at least one finding carries a real IFC GlobalId as its element identity
    assert linked["total"] >= 1
    assert any(row["ifc_global_id"] for row in linked["findings"]), \
        "expected IFC GlobalId identity to persist into findings"
    assert "by construction" in linked["identity_note"]
    # property report inventories entities with their GlobalId coverage
    rep = interop.ifc_property_report(str(IFC))
    assert rep["classes"]
    assert any(c["with_global_id"] > 0 for c in rep["classes"].values())


def test_ids_like_requirements_emit_missing_information(tmp_path):
    design = {"doors": [{"id": "D1", "is_egress": True}],   # no width_m
              "steel_members": [{"id": "SB1"}],             # no section
              "rooms": [{"id": "R1", "use": "office", "area_m2": 40.0}]}
    findings = interop.validate_information_requirements(design)
    keys = {f["rule_id"] for f in findings}
    assert "IDS-REQ-DOORS-WIDTH_M" in keys
    assert "IDS-REQ-STEEL_MEMBERS-SECTION" in keys
    for f in findings:
        assert f["finding_type"] == "missing_information"
        assert f["status"] == "info"
        assert f["missing_inputs"]
        assert "not buildingSMART IDS conformance" in \
            f["explanation"]["answer"]     # honest label
    # a complete instance raises no requirement
    complete = {"doors": [{"id": "D2", "width_m": 0.9, "is_egress": True}]}
    assert not [f for f in interop.validate_information_requirements(complete)
                if f["element"]["id"] == "D2"]
    # and they flow into a full review under the drawing_extraction owner
    p = tmp_path / "incomplete.json"
    p.write_text(json.dumps({"project": {"name": "x"}, **design}))
    r = review_drawing(str(p), explainer_backend="deterministic")
    assert any(str(f["rule_id"]).startswith("IDS-") for f in r["findings"])


def test_mock_connector_round_trip_preserves_issue_identity():
    for name in ("speckle", "revit", "autodesk_platform_services"):
        c = interop.MockConnector(name)
        st = c.status()
        assert st["available"] and st["mode"] == "mock"
        assert st["production_requirements"]["auth"]     # documented
        issues = [{"id": "ISS-1", "title": "door too narrow",
                   "severity": "High"},
                  {"title": "no id — server assigns", "severity": "Low"}]
        receipts = c.push_issues(issues)
        assert all(r["accepted"] for r in receipts)
        pulled = c.pull_issues()
        assert any(i["id"] == "ISS-1" for i in pulled)      # identity kept
        # comment round-trip
        c.add_comment("ISS-1", "G", "please verify")
        assert c.pull_comments("ISS-1")[0]["text"] == "please verify"
    # live mode is refused with production requirements, never faked
    with pytest.raises(NotImplementedError, match="production requirements"):
        interop.MockConnector("speckle", mode="live")


def test_structural_force_csv_populates_member_actions():
    design = {"steel_members": [{"id": "SB1", "section": "IPE300",
                                 "grade": "S355"},
                                {"id": "SB2", "section": "IPE200",
                                 "grade": "S355"}]}
    csv_text = ("member_id,section,grade,L_mm,laterally_restrained,"
                "Med_kNm,Ved_kN,Ned_kN\n"
                "SB1,IPE300,S355,6000,true,100.0,80.0,0.0\n"
                "SB2,IPE200,S355,7000,false,120.0,50.0,0.0\n"
                "SB-GHOST,IPE400,S355,5000,true,50.0,10.0,0.0\n")
    res = interop.import_member_forces(csv_text, design)
    assert res["matched"] == ["SB1", "SB2"]
    assert res["unmatched"] == ["SB-GHOST"]      # reported, not invented
    sb1 = next(m for m in design["steel_members"] if m["id"] == "SB1")
    assert sb1["actions"]["Med_kNm"] == 100.0
    assert sb1["L_mm"] == 6000.0 and sb1["laterally_restrained"] is True
    sb2 = next(m for m in design["steel_members"] if m["id"] == "SB2")
    assert sb2["actions"]["Med_kNm"] == 120.0 and \
        sb2["laterally_restrained"] is False
    # ghost row did not create a member
    assert len(design["steel_members"]) == 2
    # the imported actions genuinely drive a downstream check
    from src.traceable_copilot.steel_analysis import run_steel_checks
    utils = [(f.get("calculation") or {}).get("utilisation")
             for f in run_steel_checks({"steel_members": [sb2]})]
    assert any(isinstance(u, (int, float)) for u in utils)


def test_swept_path_import_is_evidence_not_compliance():
    td = {}
    csv_text = ("vehicle,path_id,clearance_min_m,tool_verdict\n"
                "fire_tender,P1,0.35,pass\n")
    res = interop.import_swept_path(csv_text, td)
    assert res["imported"] == 1
    assert td["swept_path_results"][0]["vehicle"] == "fire_tender"
    assert "not verified here" in td["swept_path_results"][0]["source"]
    assert "input, not a compliance outcome" in res["boundary"]


def test_analysis_template_and_civil_schema_are_real_contracts():
    tpl = interop.required_analysis_data_template()
    assert "member_id" in tpl and "Med_kNm" in tpl
    # the template round-trips through the importer
    design = {"steel_members": [{"id": "SB1"}]}
    res = interop.import_member_forces(tpl, design)
    assert res["matched"] == ["SB1"]
    schema = interop.civil_geometry_schema()
    assert "alignment_id" in schema["columns"]
    assert schema["units"]["radius_m"] == "m"
