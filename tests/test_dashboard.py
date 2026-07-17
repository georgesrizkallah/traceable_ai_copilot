"""Tests for the risk-profile engine and the executive dashboard generator."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.traceable_copilot.risk_index import compute_risk_profile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "multidiscipline" / "building_demo.json"


@pytest.fixture(scope="module")
def review():
    from src.traceable_copilot.engine_service import review_drawing
    return review_drawing(str(DEMO), explainer_backend="deterministic")


def test_risk_profile_shape_and_bounds(review):
    p = compute_risk_profile(review["findings"])
    o = p["overall"]
    assert 0 <= o["compliance_rate"] <= 100
    assert o["open_issues"] == o["failures"] + o["warnings"]
    assert o["weighted_risk"] >= 0
    # architectural risk is counted even when findings omit the discipline key
    assert p["by_discipline"]["architectural"]["weighted_risk"] > 0


def test_coordination_matrix_pairs(review):
    p = compute_risk_profile(review["findings"])
    m = p["coordination_matrix"]
    assert any(c["fail"] > 0 for c in m.values())          # at least one real conflict
    # every matrix cell references two named disciplines
    for c in m.values():
        assert c["a"] and c["b"] and "weighted_risk" in c


def test_top_findings_sorted_by_risk(review):
    p = compute_risk_profile(review["findings"])
    top = p["overall"]["top_findings"]
    risks = [t["risk_score"] or 0 for t in top]
    assert risks == sorted(risks, reverse=True)


def test_dashboard_html_is_self_contained(tmp_path, review):
    from src.traceable_copilot.dashboard_html import build_dashboard
    p = compute_risk_profile(review["findings"])
    out = tmp_path / "cockpit.html"
    build_dashboard(review, p, {}, str(out))
    txt = out.read_text()
    assert txt.startswith("<!DOCTYPE html>")
    # no external assets (fully offline / self-contained)
    assert "http://" not in txt and "https://" not in txt and "cdn" not in txt.lower()
    # key sections present
    for marker in ("Review Cockpit", "coordination matrix", "Findings explorer",
                   "Compliance rate", "Severity-weighted risk"):
        assert marker in txt
    # contains real finding rule ids and discipline filters
    assert "FIRE-SPRINKLER-REQ" in txt or "ACC-WC-PROVISION" in txt


def test_dashboard_includes_ml_panel_when_metrics_present(tmp_path, review):
    from src.traceable_copilot.dashboard_html import build_dashboard
    p = compute_risk_profile(review["findings"])
    ml = {"supervised": {"cross_validation": {"roc_auc_mean": 0.99},
                         "top_features": [{"feature": "cover_mm", "importance": 0.3}]},
          "building_multidiscipline": {"cv_mlp": {"roc_auc_mean": 0.99}},
          "unsupervised": {"anomaly_detection": {"injected_anomaly_detection_rate": 0.8}},
          "reinforcement": {"final_learned_norm_return": 0.99}}
    out = tmp_path / "c.html"
    build_dashboard(review, p, ml, str(out))
    txt = out.read_text()
    assert "Learned model layer" in txt and "cover_mm" in txt
