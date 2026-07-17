"""Multi-code coverage (ACI 318, ASCE 7, IBC, Eurocode) and CAD ingestion (DXF/DWG)."""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_all_four_code_families_are_indexed():
    """ACI 318, ASCE 7, IBC and Eurocode (EN 1992) must all be present in the clause index."""
    from src.traceable_copilot.faithfulness_eval import _load_clause_index
    ci = _load_clause_index()
    blob = " ".join(
        (ref + " " + str(c.get("code_family", "")) + " " + str(c.get("source_note", "")))
        for ref, c in ci.items()
    ).upper()
    assert "ACI 318" in blob, "ACI 318 clauses missing"
    assert "ASCE 7" in blob, "ASCE 7 clauses missing"
    assert "IBC" in blob, "IBC clauses missing"
    assert "EC2" in blob or "EN 1992" in blob, "Eurocode clauses missing"


def test_code_profiles_declare_the_four_families():
    """Profiles must exist that declare US (IBC/ASCE 7/ACI 318) and Eurocode coverage."""
    import json
    fams = set()
    for p in (ROOT / "data" / "profiles").glob("*.json"):
        fams |= set(json.loads(p.read_text()).get("code_families") or [])
    joined = " ".join(fams)
    assert "ACI 318" in joined
    assert "ASCE 7" in joined
    assert "IBC" in joined
    assert any("EN 1992" in f for f in fams)


def test_reviews_run_under_us_and_eurocode_profiles():
    """The engine must catch discrepancies AND passes under the new profiles without error."""
    from src.traceable_copilot.engine_service import review_drawing
    for prof in ("us_ibc_asce_aci_demo", "eurocode_demo"):
        r = review_drawing(str(ROOT / "data" / "multidiscipline" / "building_demo.json"),
                            explainer_backend="deterministic", code_profile=prof)
        statuses = {f.get("status") for f in r["findings"]}
        assert r["findings"], f"{prof} produced no findings"
        assert "pass" in statuses, f"{prof} caught no passes"
        assert {"fail", "warning"} & statuses, f"{prof} caught no discrepancies"


def test_dxf_ingestion_end_to_end():
    """A real DXF must extract geometry and produce findings through the full pipeline."""
    from src.traceable_copilot.engine_service import review_drawing
    dxf = next((ROOT / "data" / "drawings").glob("*.dxf"), None)
    if dxf is None:
        pytest.skip("no sample DXF present")
    r = review_drawing(str(dxf), explainer_backend="deterministic")
    assert r.get("design", {}).get("rooms"), "no rooms extracted from DXF"
    assert r["findings"], "no findings produced from DXF"


def test_dwg_supported_and_fails_clearly_without_converter():
    """DWG is an accepted type; without a converter it must raise an actionable message."""
    from src.traceable_copilot.drawing_ingest import supported_extensions, convert_dwg_to_dxf
    assert ".dwg" in supported_extensions()
    dxf = next((ROOT / "data" / "drawings").glob("*.dxf"), None)
    if dxf is None:
        pytest.skip("no sample file present")
    import shutil
    if shutil.which("dwg2dxf") or shutil.which("ODAFileConverter"):
        pytest.skip("a DWG converter is installed; the no-converter path is not exercised")
    with pytest.raises(ValueError) as exc:
        convert_dwg_to_dxf(str(dxf))
    assert "DXF" in str(exc.value), "the message must tell the user to export DXF"


def test_strengthened_grounding_gate_rejects_fabricated_numbers():
    """A sentence with the right vocabulary but a fabricated number must be flagged."""
    import json
    from src.traceable_copilot.rag_corpus import build_rag_corpus
    from src.traceable_copilot.rag_index import build_hybrid_index
    from src.traceable_copilot.rag_grounding import lint_answer_grounding
    rules = json.loads((ROOT / "data" / "rules.json").read_text())
    clauses = json.loads((ROOT / "data" / "clause_bank.json").read_text())
    idx = build_hybrid_index(build_rag_corpus(rules, clauses))
    hits = idx.search("Minimum egress door clear width door fail", top_k=4)
    # door vocabulary but an invented width -> must be reported as unsupported
    fabricated = "Every egress door clear width must be exactly 1.95 metres by code."
    assert fabricated in lint_answer_grounding(fabricated, hits)
