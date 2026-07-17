"""Tests for the design-revision diff engine."""

from __future__ import annotations

from src.traceable_copilot.review_diff import diff_reviews, finding_key


def _f(rule_id, etype, eid, status, measured=None, required=None, risk=10.0):
    return {
        "rule_id": rule_id,
        "rule_name": rule_id,
        "element": {"type": etype, "id": eid},
        "status": status,
        "measured_value": measured,
        "required_value": required,
        "risk_score": risk,
        "unit": "m",
    }


def _result(findings):
    return {"project": {"name": "t"}, "findings": findings}


def test_finding_key_is_stable_identity():
    f = _f("EG-R001", "door", "D2", "fail")
    assert finding_key(f) == ("EG-R001", "door", "D2")


def test_introduced_resolved_persisting():
    old = _result([
        _f("EG-R001", "door", "D2", "fail", 0.7, 0.81, 99),   # will resolve
        _f("AR-R002", "room", "R3", "warning", 1.4, 1.5, 20),  # persists
    ])
    new = _result([
        _f("AR-R002", "room", "R3", "warning", 1.4, 1.5, 20),  # persists
        _f("AR-R001", "room", "R1", "fail", 1.6, 9.0, 40),     # introduced
    ])
    d = diff_reviews(old, new)
    assert d["summary"]["resolved"] == 1
    assert d["summary"]["introduced"] == 1
    assert d["summary"]["persisting"] == 1
    assert d["resolved"][0]["element"]["id"] == "D2"
    assert d["introduced"][0]["element"]["id"] == "R1"


def test_changed_status_and_direction():
    old = _result([_f("EG-R001", "door", "D2", "fail", 0.7, 0.81, 99)])
    new = _result([_f("EG-R001", "door", "D2", "warning", 0.8, 0.81, 30)])
    d = diff_reviews(old, new)
    assert d["summary"]["changed"] == 1
    entry = d["changed"][0]
    assert entry["from"]["status"] == "fail"
    assert entry["direction"] == "improved"


def test_verdict_and_net_risk_delta():
    old = _result([_f("EG-R001", "door", "D2", "fail", 0.7, 0.81, 99)])
    new = _result([])  # everything resolved
    d = diff_reviews(old, new)
    assert d["summary"]["verdict"] == "improvement"
    assert d["summary"]["net_risk_delta"] == -99.0
    assert d["summary"]["resolved"] == 1


def test_pure_regression_verdict():
    old = _result([])
    new = _result([_f("AR-R001", "room", "R1", "fail", 1.6, 9.0, 40)])
    d = diff_reviews(old, new)
    assert d["summary"]["verdict"] == "regression"
    assert d["summary"]["introduced"] == 1


def test_real_drawings_diff_end_to_end():
    import os

    from src.traceable_copilot.engine_service import review_drawing

    base = os.path.join(os.path.dirname(__file__), "..", "data", "drawings")
    a_path = os.path.join(base, "shop_drawing_demo.dxf")
    b_path = os.path.join(base, "shop_drawing_rev_b.dxf")
    if not (os.path.exists(a_path) and os.path.exists(b_path)):
        import pytest

        pytest.skip("drawing fixtures missing")
    a = review_drawing(a_path)
    b = review_drawing(b_path)
    d = diff_reviews(a, b)
    # Rev B widened the failing egress door -> that finding resolves.
    assert any(x["element"]["id"] == "D2" for x in d["resolved"])
    # Rev B shrank the office -> new room risks are introduced.
    assert d["summary"]["introduced"] >= 1
