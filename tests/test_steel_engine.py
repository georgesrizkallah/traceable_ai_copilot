"""Steel engine (EN 1993): hand-calculation verification, section-table
self-consistency, and end-to-end from the drawing."""
from __future__ import annotations

import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_flexural_buckling_matches_hand_calculation():
    """HEB200 S355, Lcr=3.5 m, minor axis, curve c: Nb,Rd = 1655 kN."""
    from src.traceable_copilot.steel_analysis import SECTIONS, buckling_resistance
    b = buckling_resistance(SECTIONS["HEB200"], 355.0, 3500.0, axis="z")
    assert abs(b["Ncr_kN"] - 3389) < 5
    assert abs(b["lambda_bar"] - 0.904) < 0.005
    assert abs(b["chi"] - 0.597) < 0.005
    assert abs(b["Nb_Rd_kN"] - 1655) < 5


def test_bending_shear_bolt_weld_hand_values():
    from src.traceable_copilot.steel_analysis import (
        SECTIONS, bending_resistance, shear_resistance,
        bolt_shear_resistance, weld_resistance)
    assert abs(bending_resistance(SECTIONS["IPE300"], 355.0) - 223.1) < 0.2
    assert abs(bending_resistance(SECTIONS["IPE200"], 275.0) - 60.7) < 0.2
    # M20 8.8 single shear: the tabulated classic 94.1 kN
    assert abs(bolt_shear_resistance("M20", "8.8") - 94.1) < 0.1
    # fillet weld S355 a=6 l=200: 6*200*490/(sqrt3*0.9*1.25) = 301.7 kN
    assert abs(weld_resistance(6, 200, "S355") - 301.7) < 0.5
    assert shear_resistance(SECTIONS["IPE300"], 355.0) > 400   # Av-based, sane


def test_section_table_is_internally_consistent():
    """Transcription errors cannot hide: radius of gyration must match I/A and the
    tabulated area must match the plate geometry within tolerance."""
    from src.traceable_copilot.steel_analysis import SECTIONS
    known_iy_cm = {"IPE300": 12.5, "HEB200": 8.54, "IPE400": 16.5, "HEA300": 12.7}
    for name, sec in SECTIONS.items():
        a_geom = (2 * sec["b"] * sec["tf"]
                  + (sec["h"] - 2 * sec["tf"]) * sec["tw"]
                  + (4 - math.pi) * sec["r"] ** 2)
        assert abs(a_geom - sec["A"]) / sec["A"] < 0.03, f"{name} area inconsistent"
        if name in known_iy_cm:
            iy = math.sqrt(sec["Iy"] / sec["A"]) / 10.0
            assert abs(iy - known_iy_cm[name]) < 0.15, f"{name} iy inconsistent"


def test_ltb_matches_hand_calculation():
    """IPE300 S355 unrestrained over 6 m, C1 = 1.0 (hand-derived):
    Mcr = 83.1 kNm, lambda_LT = 1.639, curve a, chi_LT = 0.320, Mb,Rd = 71.3 kNm
    — 32% of the plain plastic moment, which is exactly why the unverified case
    was High severity. IPE200 S275 over 7 m: Mcr = 16.9, Mb,Rd = 14.9 kNm."""
    from src.traceable_copilot.steel_analysis import SECTIONS, ltb_resistance
    lt = ltb_resistance(SECTIONS["IPE300"], 355.0, 6000.0)
    assert abs(lt["Mcr_kNm"] - 83.1) < 0.3
    assert abs(lt["lambda_lt"] - 1.639) < 0.005
    assert lt["alpha_lt"] == 0.21  # h/b = 2.0 -> curve a (Table 6.4)
    assert abs(lt["chi_lt"] - 0.320) < 0.003
    assert abs(lt["Mb_Rd_kNm"] - 71.3) < 0.3
    lt2 = ltb_resistance(SECTIONS["IPE200"], 275.0, 7000.0)
    assert abs(lt2["Mcr_kNm"] - 16.87) < 0.1
    assert abs(lt2["Mb_Rd_kNm"] - 14.91) < 0.1


def test_torsion_properties_track_tables_and_stay_conservative():
    """Geometric Iw must reproduce published warping constants within 1.5%; the
    thin-walled It must sit BELOW the published rolled value (fillets ignored),
    so Mcr is under-estimated — conservatism by construction, not by data."""
    from src.traceable_copilot.steel_analysis import SECTIONS, torsion_properties
    published = {  # (It cm4, Iw 1e3 cm6) from standard European section tables
        "IPE200": (6.98, 12.99), "IPE300": (20.12, 125.9), "IPE400": (51.08, 490.0)}
    for name, (it_cm4, iw_e3cm6) in published.items():
        tp = torsion_properties(SECTIONS[name])
        assert abs(tp["Iw_mm6"] / (iw_e3cm6 * 1e9) - 1.0) < 0.015, name
        assert 0.6 < tp["It_mm4"] / (it_cm4 * 1e4) < 1.0, name


def test_short_beam_ltb_may_be_ignored():
    """lambda_LT <= 0.2 -> chi_LT = 1.0 per 6.3.2.2(4): a stocky beam is not
    penalised by the LTB machinery."""
    from src.traceable_copilot.steel_analysis import SECTIONS, ltb_resistance, bending_resistance
    lt = ltb_resistance(SECTIONS["HEB300"], 235.0, 400.0)
    assert lt["lambda_lt"] <= 0.2 and lt["chi_lt"] == 1.0
    assert abs(lt["Mb_Rd_kNm"] - bending_resistance(SECTIONS["HEB300"], 235.0)) < 0.01


def test_classification_flags_class_boundaries():
    from src.traceable_copilot.steel_analysis import SECTIONS, classify
    # IPE and HEB rolled sections are class 1 in bending at S355
    for name in ("IPE200", "IPE300", "IPE500", "HEB200", "HEB300"):
        assert classify(SECTIONS[name], 355.0) == 1, name
    # the classifier must catch the genuine boundary case: HEA300's wide thin
    # flanges (c/t = 8.48 > 10*eps = 8.14 at S355) make it class 3 — plastic
    # verification would be invalid and the engine fails it rather than passing it
    assert classify(SECTIONS["HEA300"], 355.0) == 3
    # ...while at S235 (eps = 1.0) the same section is class 1/2
    assert classify(SECTIONS["HEA300"], 235.0) <= 2


def test_steel_checks_end_to_end_from_the_drawing():
    from src.traceable_copilot.engine_service import review_drawing
    r = review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                       explainer_backend="deterministic")
    ing = r["design"]["ingestion"]
    assert ing["steel_members_parsed"] == 3 and ing["connections_parsed"] == 2
    stl = {(f["rule_id"], f["element"]["id"]): f for f in r["findings"]
           if f.get("discipline") == "steel"}
    # the deliberately overloaded IPE200 fails bending; the rest pass
    assert stl[("STL-BENDING-ULS", "SB2")]["status"] == "fail"
    assert stl[("STL-BENDING-ULS", "SB1")]["status"] == "pass"
    # SB2 (unrestrained IPE200 S275 over 7 m) is now VERIFIED for LTB, and LTB
    # governs: Mb,Rd = 14.9 kNm << Mpl,Rd = 60.7 kNm against Med = 95 kNm
    ltb = stl[("STL-LTB", "SB2")]
    assert ltb["status"] == "fail"
    assert abs(ltb["required_value"] - 14.9) < 0.1
    assert ltb["calculation"]["utilisation"] > 6.0
    # SB1 is declared restrained -> no LTB finding for it
    assert ("STL-LTB", "SB1") not in stl
    assert stl[("STL-COMPRESSION-BUCKLING", "SC1")]["status"] == "pass"
    assert abs(stl[("STL-COMPRESSION-BUCKLING", "SC1")]["required_value"] - 1655.4) < 1
    assert stl[("STL-BOLT-SHEAR", "BG1")]["status"] == "pass"
    # every steel finding cites EN 1993 and the clause exists in the bank
    from src.traceable_copilot.faithfulness_eval import _load_clause_index
    idx = _load_clause_index()
    for f in stl.values():
        assert f["clause_reference"].startswith("EN 1993")
        assert f["clause_reference"] in idx, f["clause_reference"]


def test_unknown_section_is_missing_information_not_a_pass():
    from src.traceable_copilot.steel_analysis import run_steel_checks
    out = run_steel_checks({"steel_members": [
        {"id": "X1", "section": "UB406x178x74", "grade": "S355",
         "actions": {"Med_kNm": 100}}]})
    assert len(out) == 1 and out[0]["rule_id"] == "STL-SECTION-UNKNOWN"
    assert out[0]["status"] == "warning"


def test_new_engine_explanations_pass_the_faithfulness_gate():
    """Every steel and geotechnical explanation must ground: citation resolves and
    every number traces to the finding's evidence or the cited clause."""
    from src.traceable_copilot.engine_service import review_drawing
    from src.traceable_copilot.faithfulness_eval import assess_finding, _load_clause_index
    idx = _load_clause_index()
    r = review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                       explainer_backend="deterministic")
    new = [f for f in r["findings"] if f.get("discipline") in ("steel", "geotechnical")]
    assert new, "no new-engine findings"
    for f in new:
        a = assess_finding(f, idx)
        assert a["grounded"], (f["rule_id"], f["element"]["id"], a["ungrounded_numbers"])


def test_explainer_quotes_the_findings_own_clause_not_a_lookalike():
    """The narration must quote the finding's authoritative clause_reference; a
    bolt-shear finding must never quote an ACI slab clause fetched by similarity."""
    from src.traceable_copilot.engine_service import review_drawing
    r = review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                       explainer_backend="deterministic")
    for f in r["findings"]:
        ref = str(f.get("clause_reference") or "")
        ans = (f.get("explanation") or {}).get("answer", "")
        if f.get("discipline") in ("steel", "geotechnical") and ref:
            assert f"[clause:{ref}:" in ans or ref in ans.split("retrieved evidence")[0], \
                (f["rule_id"], ans[:120])
            # the quoted evidence token must carry the same reference
            import re
            m = re.search(r"\[clause:([^:\]]+):", ans)
            if m:
                assert m.group(1).strip() == ref, (f["rule_id"], m.group(1), ref)
