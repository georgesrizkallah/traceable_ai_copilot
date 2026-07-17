"""Multi-reviewer governance: RBAC, conflict detection, waiver required
fields, finalization gates, and an append-only audit trail. Roles are
simulated locally — the tests exercise authorization logic, not
authentication."""
from __future__ import annotations

import json

import pytest

from src.traceable_copilot import collaboration as co
from src.traceable_copilot.reviewer_workflow import workflow_key

STEEL = {"rule_id": "STL-BENDING-ULS", "element": {"id": "SB2"},
         "discipline": "steel", "severity": "High", "status": "fail"}
GEO = {"rule_id": "GEO-BEARING", "element": {"id": "F1"},
       "discipline": "geotechnical", "severity": "High", "status": "fail"}
LOW = {"rule_id": "DIM-R003", "element": {"id": "R2"},
       "discipline": "building_compliance", "severity": "Low",
       "status": "warning"}


def _store():
    s = co.new_store("pilot")
    co.add_user(s, "admin", "admin")
    co.add_user(s, "lead", "lead_reviewer")
    co.add_user(s, "steel_rev", "discipline_reviewer", discipline="steel")
    co.add_user(s, "viewer", "viewer")
    co.add_user(s, "client", "client_observer")
    return s


def test_permission_checks_per_role_and_discipline():
    s = _store()
    # capability matrix
    assert co.can(s, "lead", "waive_finding")
    assert not co.can(s, "steel_rev", "waive_finding")
    assert not co.can(s, "client", "accept_finding")
    assert co.can(s, "client", "comment")
    assert not co.can(s, "viewer", "comment")
    assert co.can(s, "viewer", "view")
    assert co.can(s, "admin", "export_final_report")
    assert not co.can(s, "steel_rev", "export_final_report")
    # discipline scoping: steel reviewer acts on steel, not geotech
    assert co.can(s, "steel_rev", "accept_finding", STEEL)
    assert not co.can(s, "steel_rev", "accept_finding", GEO)
    # require() raises and records the denial in the audit trail
    with pytest.raises(co.PermissionError_):
        co.require(s, "client", "accept_finding", STEEL)
    assert any(a["action"] == "denied:accept_finding" and not a["allowed"]
               for a in s["audit"])


def test_conflict_detection_between_two_reviewers():
    s = _store()
    co.submit_decision(s, "steel_rev", STEEL, "accepted",
                       comment="checked")
    res = co.submit_decision(s, "lead", STEEL, "rejected_false_positive",
                             reason="superseded by rev C")
    assert res["conflict"] is not None
    c = res["conflict"]
    assert c["decision_a"] == "accepted"
    assert c["decision_b"] == "rejected_false_positive"
    assert {c["reviewer_a"], c["reviewer_b"]} == {"steel_rev", "lead"}
    assert c in s["conflicts"] and c["status"] == "open"
    # the same reviewer changing their own mind is NOT a conflict
    s2 = _store()
    co.submit_decision(s2, "lead", STEEL, "accepted", comment="a")
    res2 = co.submit_decision(s2, "lead", STEEL, "rejected_false_positive",
                              reason="reconsidered")
    assert res2["conflict"] is None
    # a lead resolves the conflict with a rationale
    resolved = co.resolve_conflict(s, "lead", c["conflict_id"],
                                   "uphold_reject", "rev C confirms upgrade")
    assert resolved["status"] == "resolved"
    with pytest.raises(ValueError, match="rationale"):
        co.resolve_conflict(_conflicted_store(), "lead",
                            _first_conflict_id(), "x", "")


def _conflicted_store():
    s = _store()
    co.submit_decision(s, "steel_rev", STEEL, "accepted", comment="a")
    co.submit_decision(s, "lead", STEEL, "rejected_false_positive",
                       reason="b")
    return s


def _first_conflict_id():
    return _conflicted_store()["conflicts"][0]["conflict_id"]


def test_changed_evidence_invalidates_prior_decision():
    s = _store()
    co.submit_decision(s, "steel_rev", STEEL, "accepted", comment="ok")
    # an assumption the finding relied on is later rejected
    drifted = {**STEEL, "assumption_invalidated": True}
    inv = co.invalidate_stale_decisions(s, [drifted])
    assert inv and "assumption" in inv[0]["reason"]
    key = workflow_key(STEEL)
    assert s["decisions"][key]["current_review_status"] == \
        "reopened_evidence_changed"
    # extraction rejection does the same
    s2 = _store()
    co.submit_decision(s2, "lead", GEO, "resolved",
                       resolution_note="enlarged base")
    inv2 = co.invalidate_stale_decisions(
        s2, [{**GEO, "extraction_invalidated": True}])
    assert inv2 and "extraction" in inv2[0]["reason"]


def test_waiver_required_fields():
    s = _store()
    with pytest.raises(ValueError, match="requires all of"):
        co.create_waiver(s, "lead", finding_id="STL@SB2", reason="",
                         risk_accepted="x", residual_risk="y")
    # non-approver role cannot waive at all
    with pytest.raises(co.PermissionError_):
        co.create_waiver(s, "steel_rev", finding_id="STL@SB2",
                         reason="r", risk_accepted="a", residual_risk="low")
    w = co.create_waiver(s, "lead", finding_id="STL@SB2",
                         reason="temporary derogation pending rev D",
                         risk_accepted="reduced capacity margin",
                         residual_risk="low with load restriction",
                         affected_disciplines=["steel"],
                         expiry="rev D", revision_scope="current")
    for k in ("waiver_id", "finding_id", "reason", "risk_accepted",
              "approver", "residual_risk", "affected_disciplines",
              "expiry", "revision_scope"):
        assert k in w
    assert w["approver"] == "lead" and w["active"] is True


def test_finalization_blocked_by_unresolved_critical_issues():
    s = _store()
    st = co.finalization_status(s, [STEEL, GEO])
    assert not st["can_finalize"]
    assert len(st["blockers"]) == 2      # both high-severity, both open
    with pytest.raises(ValueError, match="cannot be marked complete"):
        co.finalize_package(s, "lead", [STEEL, GEO])
    assert any(a["action"] == "finalize_blocked" for a in s["audit"])
    # an open conflict alone also blocks
    s2 = _conflicted_store()
    assert not co.finalization_status(s2, [LOW])["can_finalize"]


def test_finalization_allowed_only_with_disposed_or_waived():
    s = _store()
    # dispose steel (reject), waive geo — then finalize succeeds
    co.submit_decision(s, "steel_rev", STEEL, "rejected_false_positive",
                       reason="not applicable to this member")
    co.create_waiver(s, "lead", finding_id=workflow_key(GEO),
                     reason="interim monitoring regime approved",
                     risk_accepted="settlement within monitored bounds",
                     residual_risk="low under monitoring")
    st = co.finalization_status(s, [STEEL, GEO])
    assert st["can_finalize"], st["blockers"]
    fin = co.finalize_package(s, "lead", [STEEL, GEO])
    assert fin["by"] == "lead"
    assert workflow_key(GEO) in fin["waivers_relied_on"]
    # a viewer may never finalize
    with pytest.raises(co.PermissionError_):
        co.finalize_package(_store(), "viewer", [LOW])


def test_threaded_comments_mentions_and_unresolved_count():
    s = _store()
    key = workflow_key(STEEL)
    c1 = co.add_comment(s, "lead", key, "please confirm the restraint",
                        mentions=["steel_rev"], assign_to="steel_rev")
    co.add_comment(s, "steel_rev", key, "restraint confirmed",
                   parent_id=c1["comment_id"], discipline="steel")
    assert co.unresolved_comment_count(s, key) == 2
    assert co.unresolved_comment_count(s) == 2
    # assigned-to view surfaces the mention
    mine = co.assigned_to(s, "steel_rev")
    assert key in mine["mentioned_or_assigned_findings"]
    co.resolve_comment(s, "lead", key, c1["comment_id"])
    assert co.unresolved_comment_count(s, key) == 1
    # empty comment refused; viewer cannot comment
    with pytest.raises(ValueError, match="empty"):
        co.add_comment(s, "lead", key, "   ")
    with pytest.raises(co.PermissionError_):
        co.add_comment(s, "viewer", key, "hi")


def test_audit_trail_records_all_reviewer_actions(tmp_path):
    s = _store()
    co.submit_decision(s, "lead", STEEL, "accepted", comment="ok")
    co.add_comment(s, "lead", workflow_key(STEEL), "note")
    co.create_waiver(s, "lead", finding_id="X@Y", reason="r",
                     risk_accepted="a", residual_risk="low")
    actions = [a["action"] for a in s["audit"]]
    assert any(a.startswith("decision:") for a in actions)
    assert "comment" in actions and "waive" in actions
    assert "add_user" in actions
    # audit is append-only and sequence-numbered
    seqs = [a["seq"] for a in s["audit"]]
    assert seqs == sorted(seqs) and seqs == list(range(1, len(seqs) + 1))
    # every entry names an actor
    assert all(a["actor"] for a in s["audit"])


def test_store_persists_and_migrates(tmp_path):
    s = _store()
    co.submit_decision(s, "lead", STEEL, "accepted", comment="ok")
    p = tmp_path / "store.json"
    co.save_store(s, p)
    loaded = co.load_store(p)
    assert loaded["project"] == "pilot"
    assert loaded["store_version"] == co.STORE_VERSION
    assert "no secrets" not in json.dumps(loaded)  # sanity: nothing weird
    # a v1 store migrates forward, gaining the new collections
    legacy = {"store_version": 1, "project": "old", "users": {},
              "decisions": {}, "audit": []}
    p2 = tmp_path / "legacy.json"
    p2.write_text(json.dumps(legacy))
    m = co.load_store(p2)
    assert m["store_version"] == co.STORE_VERSION
    assert "waivers" in m and "conflicts" in m and "comments" in m
    # production auth requirements are documented, not implemented
    assert "SSO" in co.PRODUCTION_AUTH_REQUIREMENTS["identity"]
    assert "must not be exposed as a security boundary" in \
        co.PRODUCTION_AUTH_REQUIREMENTS["note"]
