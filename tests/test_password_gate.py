"""The cloud-deployment password gate: open when unconfigured, blocking when set,
admitting an authenticated session."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_gate_open_when_no_password_configured():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    os.environ.pop("CODETRACE_PASSWORD", None)
    at = AppTest.from_file(str(ROOT / "app_streamlit.py"), default_timeout=90)
    at.run()
    assert not at.exception
    assert not any("private" in (c.value or "") for c in at.caption)


def test_gate_blocks_and_rejects_wrong_password():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    os.environ["CODETRACE_PASSWORD"] = "gate-test-pw"
    try:
        at = AppTest.from_file(str(ROOT / "app_streamlit.py"), default_timeout=90)
        at.run()
        assert any("private" in (c.value or "") for c in at.caption), "gate not shown"
        # nothing beyond the gate rendered
        assert len(at.tabs) == 0
        # wrong password -> explicit rejection
        list(at.text_input)[0].set_value("wrong-password")
        list(at.button)[0].click()
        at.run()
        assert any("Incorrect" in (e.value or "") for e in at.error)
    finally:
        os.environ.pop("CODETRACE_PASSWORD", None)


def test_authenticated_session_passes_gate():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    os.environ["CODETRACE_PASSWORD"] = "gate-test-pw"
    try:
        at = AppTest.from_file(str(ROOT / "app_streamlit.py"), default_timeout=90)
        at.session_state["authenticated"] = True
        at.run()
        assert not at.exception
        # past the gate: the real app rendered (sidebar caption, no 'private' notice)
        assert not any("private" in (c.value or "") for c in at.caption)
    finally:
        os.environ.pop("CODETRACE_PASSWORD", None)
