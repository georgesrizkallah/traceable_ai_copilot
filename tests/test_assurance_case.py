"""Assurance case: every public metric claim maps to an artifact, an
unsupported block-impact claim fails the release gate, stale evidence marks a
claim partially verified, unsafe wording is rejected by the marketing
validator, and known gaps appear as limitations rather than capability
claims. The product proves what it says about itself."""
from __future__ import annotations

import json

import pytest

from src.traceable_copilot import assurance_case as ac


@pytest.mark.slow
def test_every_metric_claim_maps_to_an_artifact():
    case = ac.generate_assurance_case()
    metric_types = {"deterministic_execution", "grounding_faithfulness",
                    "benchmark_performance"}
    for c in case["claims"]:
        assert c["evidence_artifacts"], c["claim_id"]
        assert c["tests"], c["claim_id"]
        assert c["claim_id"] and c["claim_text"]
        assert c["allowed_marketing_wording"]
        assert c["status"] in ac.STATUSES
        assert c["owner"] and c["release_gate_impact"] in (
            "block", "downgrade", "none")
        if c["claim_type"] in metric_types:
            # a metric claim must have at least one PRESENT evidence artifact
            assert c["evidence_present"], \
                f"{c['claim_id']} metric claim has no present artifact"
    # the three metric claims are all represented
    assert metric_types <= {c["claim_type"] for c in case["claims"]}


def test_unsupported_block_claim_fails_release_gate(monkeypatch):
    # force the deterministic (block-impact) claim to not_verified
    real = ac._ac_probe_deterministic

    def broken():
        return "not_verified", "simulated verify failure"

    monkeypatch.setattr(ac, "_ac_probe_deterministic", broken)
    # rebuild the register so the monkeypatched probe is used
    case = ac.generate_assurance_case()
    det = next(c for c in case["claims"] if c["claim_id"] == "AC-DET-001")
    assert det["status"] == "not_verified"
    assert det["release_gate_impact"] == "block"
    from src.traceable_copilot.release_gates import gate_assurance
    assert gate_assurance() is False       # the gate must fail
    monkeypatch.setattr(ac, "_ac_probe_deterministic", real)


@pytest.mark.slow
def test_stale_evidence_marks_claim_partially_verified(monkeypatch):
    # a claim whose probe says verified but whose artifact is missing is
    # capped at partially_verified — the generator never rounds up
    def fresh(rel):
        return rel != "evaluation/scorecard.json"   # pretend it's missing

    monkeypatch.setattr(ac, "_ac_artifact_fresh", fresh)
    case = ac.generate_assurance_case()
    gnd = next(c for c in case["claims"] if c["claim_id"] == "AC-GND-001")
    # scorecard.json is one of its evidence artifacts → capped
    assert gnd["status"] == "partially_verified"
    assert "missing artifacts" in gnd["verification_note"]


def test_unsafe_wording_is_rejected(tmp_path, monkeypatch):
    # write a file that makes a prohibited affirmative claim
    bad = tmp_path / "OVERCLAIM.md"
    bad.write_text("Our system never hallucinates and is tamper-proof.\n"
                   "It replaces the engineer entirely.\n")
    monkeypatch.setattr(ac, "_ROOT", tmp_path)
    res = ac.validate_marketing_copy(["OVERCLAIM.md"])
    assert not res["clean"]
    phrases = {v["phrase"] for v in res["violations"]}
    assert "never hallucinates" in phrases
    assert "tamper-proof" in phrases
    # each violation names the claim(s) it breaches
    assert all(v["claims"] for v in res["violations"])


def test_defensive_negations_are_allowed(tmp_path, monkeypatch):
    ok = tmp_path / "HONEST.md"
    ok.write_text("The system does not replace the engineer and is not "
                  "tamper-proof; it never claims to be certified code.\n")
    monkeypatch.setattr(ac, "_ROOT", tmp_path)
    res = ac.validate_marketing_copy(["HONEST.md"])
    assert res["clean"], res["violations"]


@pytest.mark.slow
def test_known_gaps_appear_as_limitations_not_claims():
    case = ac.generate_assurance_case()
    lim = [c for c in case["claims"] if c["claim_type"] == "limitation"]
    assert lim, "a limitation claim must exist"
    l = lim[0]
    # a limitation carries no release-gate blocking power and names gaps
    assert l["release_gate_impact"] == "none"
    assert "limitations" in l["claim_text"].lower()
    for term in ("synthetic", "demonstration", "simulated"):
        assert term in l["claim_text"].lower()
    # partially/not-verified claims carry residual risks, never silent
    for c in case["claims"]:
        if c["status"] != "verified":
            assert c["residual_risks"]


@pytest.mark.slow
def test_assurance_case_is_generatable_and_reportable(tmp_path):
    p = ac.write_assurance_case(tmp_path / "assurance_case.json")
    data = json.loads(p.read_text())
    assert data["schema"] == "assurance-case-v1"
    assert data["summary"]["total"] == 10
    # deterministic serialization
    p2 = ac.write_assurance_case(tmp_path / "assurance_case2.json")
    assert p.read_text() == p2.read_text()
    # report section renders every claim
    section = ac.assurance_report_section(data)
    joined = "\n".join(section)
    assert "Verified Claims and Residual Risks" in joined
    for c in data["claims"]:
        assert c["claim_id"] in joined
    # boundary statement present
    assert "never rounded up" in data["boundary"]
