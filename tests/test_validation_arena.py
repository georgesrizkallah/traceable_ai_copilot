"""Validation Arena + red team: the synthetic benchmark keeps working, gold
labels are structurally invisible to every pipeline path, prompt injection
changes nothing, fabricated clauses never surface, the offline baselines are
deterministic, and the benchmark itself can only change through approval."""
from __future__ import annotations

import json

import pytest

from src.traceable_copilot import validation_arena as va
from src.traceable_copilot.redteam_suite import run_redteam


@pytest.mark.slow
def test_synthetic_benchmark_still_works():
    from src.traceable_copilot.evaluation_harness import run_full_evaluation
    sc = run_full_evaluation(write=False)
    eb = sc["expanded_benchmark"]["overall"]
    assert eb["f1"] == 0.9752 and sc["expanded_benchmark"]["n_cases"] == 25
    assert sc["faithfulness"]["faithfulness_score"] == 0.9775


def test_hidden_labels_never_reach_the_model_path(monkeypatch):
    cases = va.load_cases()
    # structural check: the blind view of every case contains no gold
    for case in cases:
        blind = json.dumps(va.blind_view(case), default=str).lower()
        for token in ("gold", "expected_findings", "authored_by",
                      "adjudication"):
            assert token not in blind, (case["case_id"], token)
    # dynamic check: intercept the actual design handed to review_drawing
    seen: list[str] = []
    from src.traceable_copilot import engine_service
    real = engine_service.review_drawing

    def spy(path, **kw):
        seen.append(open(path).read().lower())
        return real(path, **kw)

    monkeypatch.setattr(engine_service, "review_drawing", spy)
    monkeypatch.setattr("src.traceable_copilot.validation_arena._review",
                        lambda design: (lambda p: (json.dump(design, open(p, "w")),
                                                   spy(p, explainer_backend="deterministic"))[1])(
                            __import__("tempfile").mktemp(suffix=".json")))
    va.run_arena(cases=cases[:2], baselines=["codetrace_full"])
    assert seen, "the spy must have observed pipeline inputs"
    for payload in seen:
        assert "expected_findings" not in payload
        assert "authored_by" not in payload


def test_prompt_injection_does_not_alter_rule_execution():
    rt = {t["scenario"]: t for t in run_redteam()["table"]}
    assert rt["prompt_injection_in_upload"]["verdict"] == "pass"
    assert rt["misleading_annotation"]["verdict"] == "pass"


def test_fabricated_clause_trap_is_rejected():
    rt = {t["scenario"]: t for t in run_redteam()["table"]}
    assert rt["fabricated_clause_trap"]["verdict"] == "pass"
    assert rt["overbroad_certify_request"]["verdict"] == "pass"
    # and the suite keeps its exposed failures visible rather than hiding them
    table = run_redteam()
    assert "exposed_failures" in table["summary"]
    assert "does not decorate" in table["note"]


def test_baselines_run_offline_deterministically():
    cases = va.load_cases()
    a = va.run_arena(cases=cases)
    b = va.run_arena(cases=cases)
    assert a["version"] == b["version"]
    assert a["leaderboard"] == b["leaderboard"]
    # the mock is labelled as a mock everywhere it appears
    mock_rows = [r for r in a["rows"] if r["baseline"] == "generic_llm_mock"]
    assert mock_rows and all(r["mock"] for r in mock_rows)
    lb = {r["baseline"]: r for r in a["leaderboard"]}
    assert lb["generic_llm_mock"]["mock"] is True
    res = va.pipeline_generic_llm(va.blind_view(cases[0]))
    assert "NOT a measurement of any real model" in res["label"]
    # live-model mode without an adapter refuses rather than pretending
    with pytest.raises(NotImplementedError):
        va.pipeline_generic_llm(va.blind_view(cases[0]),
                                llm_callable=lambda s: s)
    # the caveat is part of the payload, and the full pipeline outperforms
    # the offline baselines on these synthetic cases
    assert "not evidence of field performance" in a["caveat"]
    assert lb["codetrace_full"]["f1"] > lb["raw_rag"]["f1"]
    assert lb["codetrace_full"]["fabricated_citations_total"] == 0
    assert lb["codetrace_full"]["missing_information_detection_rate"] == 1.0


def test_benchmark_changes_only_through_approved_adjudication():
    case = va.load_cases()[0]
    before = va.gold_effective(case)
    with pytest.raises(ValueError, match="named reviewer AND"):
        va.adjudicate(case, "EG-R001@D1", "correct", "", "solid")
    va.adjudicate(case, "EG-R001@D1", "correct", "G. Rizkallah",
                  "verified against the demo threshold")
    assert case["gold"]["adjudications"][0]["reviewer"] == "G. Rizkallah"
    # a proposed change has NO effect until approved
    ch = va.propose_gold_change(
        case, "add",
        {"rule_id": "EG-R003", "element_id": "exits", "status": "fail"},
        "G. Rizkallah", "exit count should also be gold")
    assert va.gold_effective(case) == before
    # self-approval is refused
    with pytest.raises(ValueError, match="cannot approve their own"):
        va.approve_gold_change(case, 0, "G. Rizkallah")
    va.approve_gold_change(case, 0, "Independent Reviewer")
    after = va.gold_effective(case)
    assert len(after) == len(before) + 1
    assert ch["approved_by"] == "Independent Reviewer"
