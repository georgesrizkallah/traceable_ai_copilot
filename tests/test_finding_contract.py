"""The per-finding contract: every finding a full review emits — from either
schema generation — must satisfy the point-8 contract, with deterministic
derivations and no overwriting of engine-provided values."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _ga():
    from src.traceable_copilot.engine_service import review_drawing
    return review_drawing(str(ROOT / "data" / "drawings" / "structural_ga_demo.dxf"),
                          explainer_backend="deterministic")


def test_every_finding_from_a_full_review_satisfies_the_contract():
    from src.traceable_copilot.finding_contract import validate_finding
    r = _ga()
    assert r["findings"]
    for f in r["findings"]:
        assert validate_finding(f) == [], (f["rule_id"], validate_finding(f))


def test_severity_and_reviewer_flag_derivation_hand_checked():
    """SB2's LTB failure at utilisation 6.4 must be critical and flagged for
    human review; a passing finding must be severity none and unflagged."""
    r = _ga()
    by = {(f["rule_id"], f["element"]["id"]): f for f in r["findings"]}
    ltb = by[("STL-LTB", "SB2")]
    assert ltb["severity"] == "critical" and ltb["human_reviewer_required"] is True
    assert "C1 = 1.0" in " ".join(ltb["assumptions"])
    assert "unbraced length (Lcr or L)" in ltb["required_inputs"]
    ok = by[("STL-BENDING-ULS", "SB1")]
    assert ok["severity"] == "none" and ok["human_reviewer_required"] is False
    assert ok["recommended_action"]  # present even on passes


def test_rich_schema_values_are_preserved_not_overwritten():
    """The architectural engine's own severity/confidence are authoritative:
    hardening fills gaps, it never replaces engine values."""
    from src.traceable_copilot.finding_contract import harden_finding
    f = {"rule_id": "EG-R001", "status": "fail", "severity": "engine-set",
         "confidence": 0.87, "element": {"id": "D1"}, "calculation": {},
         "remediation": "widen the door"}
    out = harden_finding(dict(f), "high")
    assert out["severity"] == "engine-set" and out["confidence"] == 0.87
    assert out["recommended_action"] == "widen the door"
    assert out["human_reviewer_required"] is True


def test_missing_information_rules_carry_missing_inputs():
    from src.traceable_copilot.steel_analysis import run_steel_checks
    from src.traceable_copilot.finding_contract import harden_finding
    out = run_steel_checks({"steel_members": [
        {"id": "X1", "section": "UB406x178x74", "grade": "S355",
         "actions": {"Med_kNm": 100}}]})
    f = harden_finding(next(x for x in out if x["rule_id"] == "STL-SECTION-UNKNOWN"))
    assert f["missing_inputs"] == ["section properties in library"]
    assert f["available_inputs"] == []
    assert f["human_reviewer_required"] is True


def test_contract_hardening_is_deterministic_and_idempotent():
    from src.traceable_copilot.finding_contract import harden_finding
    f = {"rule_id": "GEO-BEARING", "status": "warning", "element": {"id": "F1"},
         "calculation": {"utilisation": 0.95}}
    once = harden_finding(dict(f), "medium")
    twice = harden_finding(dict(once), "medium")
    assert once == twice
    assert once["severity"] == "medium"
    assert "drained soil parameters as stated on the schedule" in once["assumptions"]
