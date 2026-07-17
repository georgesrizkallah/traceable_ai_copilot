"""Smoke tests for the Streamlit web app and the Word report generator.

Both are optional deliverables with heavy dependencies, so the tests skip cleanly
when those packages are absent rather than failing the core suite.
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_streamlit_app_renders_landing():
    pytest.importorskip("streamlit")
    pytest.importorskip("pandas")
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app_streamlit.py"), default_timeout=90).run()
    assert not at.exception
    assert at.title and "Traceable AI Copilot" in at.title[0].value


@pytest.mark.slow
def test_streamlit_app_renders_full_review():
    pytest.importorskip("streamlit")
    pytest.importorskip("pandas")
    from streamlit.testing.v1 import AppTest

    from src.traceable_copilot.engine_service import review_drawing
    at = AppTest.from_file(str(ROOT / "app_streamlit.py"), default_timeout=120)
    at.session_state["review"] = review_drawing(
        str(ROOT / "data" / "structural" / "loaded_frame_demo.json"),
        explainer_backend="deterministic")
    at.run()
    assert not at.exception
    assert len(at.tabs) == 11         # all product tabs render with a populated review (incl. Live Proof + Panel)


@pytest.mark.slow
def test_word_report_builds_and_is_valid():
    pytest.importorskip("docx")
    import build_word_report
    out = build_word_report.build()
    assert Path(out).exists() and Path(out).stat().st_size > 50_000
    # the document must open and contain the title and chapter headings
    from docx import Document
    doc = Document(str(out))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Traceable AI Copilot" in text
    assert "Abstract" in text
    assert any("Conclusion" in p.text for p in doc.paragraphs)
    # academic scaffolding must be present
    assert "Literature Review and Positioning" in text
    assert "Research Methodology" in text
    assert "Research Questions" in text or "research questions" in text
    assert "Eastman" in text and "Kipf" in text          # real citations present
    # critical discussion / design rationale must be present
    assert "Critical Discussion" in text
    assert "trustworthy AI" in text and "greatest weakness" in text.lower()


def test_live_proof_guarantees_hold():
    """The Live Proof demo's three claims must actually hold: determinism (identical Merkle
    root across runs), tamper-evidence (a flipped finding fails verification), and grounded
    citation (a genuine explanation passes, a fabricated one is rejected)."""
    import copy
    from src.traceable_copilot.engine_service import review_drawing
    from src.traceable_copilot.audit_trail import build_manifest, verify_manifest
    from src.traceable_copilot.faithfulness_eval import assess_finding, _load_clause_index

    r = review_drawing("data/structural/loaded_frame_demo.json", explainer_backend="deterministic")
    findings = r["findings"]
    inputs = {"design": r.get("design"), "rules": {}}

    # 1. determinism
    root_a = build_manifest(findings, inputs).root
    root_b = build_manifest(copy.deepcopy(findings), inputs).root
    assert root_a == root_b, "determinism proof failed: roots differ"

    # 2. tamper-evidence
    sealed = build_manifest(findings, inputs)
    tampered = copy.deepcopy(findings)
    for f in tampered:
        if f.get("status") in ("fail", "warning"):
            f["status"] = "pass"
            break
    else:
        tampered[0]["measured_value"] = -999
    assert verify_manifest(sealed, tampered, inputs)["verified"] is False, "tamper proof failed"

    # 3. grounded citation
    cidx = _load_clause_index()
    ref = next(iter(cidx), "")
    genuine = {"finding_id": "OK", "clause_reference": ref, "measured_value": 6.5,
               "required_value": 9.0,
               "explanation": {"answer": "Measured 6.50 m2 against required 9.00 m2 per the cited clause."}}
    fabricated = {"finding_id": "BAD", "clause_reference": "IBC 9000.42", "measured_value": 6.5,
                  "required_value": 9.0,
                  "explanation": {"answer": "Measured 6.50 m2 but IBC 9000.42 requires 42.0 m2 minimum."}}
    assert assess_finding(genuine, cidx)["grounded"] is True, "genuine explanation should pass"
    assert assess_finding(fabricated, cidx)["grounded"] is False, "fabricated explanation must be rejected"
