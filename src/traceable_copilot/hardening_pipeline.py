"""v0.12 code-hardening output generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .contract_harness import build_contract_test_report
from .explainability_linter import build_explainability_lint_report
from .guid_traceability import build_guid_traceability_audit
from .invariant_fuzzer import run_invariant_fuzzer
from .loader import load_json, save_json
from .sdk_generator import build_sdk_manifest
from .schema_contract import build_openapi_contract
from .sqlite_store import build_sqlite_persistence_audit


def write_v12_outputs(*, root: Path, cases_dir: Path, results: dict[str, Any], benchmark: dict[str, Any], v11_scorecard: dict[str, Any], out: Path, rules: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    db_path = out / "codetrace_v12_review_store.sqlite"
    persistence = build_sqlite_persistence_audit(results, db_path)
    save_json(persistence, out / "sqlite_persistence_audit_v12.json")

    contract_tests = build_contract_test_report(results)
    save_json(contract_tests, out / "api_contract_test_report_v12.json")

    sdk_manifest = build_sdk_manifest(build_openapi_contract(), out / "codetrace_client_v12.py")
    save_json(sdk_manifest, out / "sdk_manifest_v12.json")

    base_case_path = cases_dir / "case_10_mixed_use_high_risk.json"
    if base_case_path.exists():
        base_design = load_json(base_case_path)
        fuzzer = run_invariant_fuzzer(base_design, rules, occupancy_profile=occupancy_profile, seeds=40)
        save_json(fuzzer, out / "deterministic_invariant_fuzzer_v12.json")
        result = results.get(base_case_path.name, {})
        guid = build_guid_traceability_audit(base_design, result)
        save_json(guid, out / "guid_traceability_audit_v12.json")
    else:
        fuzzer = {"status": "case_missing"}
        guid = {"status": "case_missing"}

    explainability = build_explainability_lint_report(results)
    save_json(explainability, out / "explainability_lint_report_v12.json")

    scorecard = build_v12_scorecard(
        benchmark=benchmark,
        v11_scorecard=v11_scorecard,
        persistence=persistence,
        contract_tests=contract_tests,
        sdk_manifest=sdk_manifest,
        fuzzer=fuzzer,
        guid=guid,
        explainability=explainability,
    )
    save_json(scorecard, out / "v12_code_hardening_scorecard.json")

    return {
        "persistence": persistence,
        "contract_tests": contract_tests,
        "sdk_manifest": sdk_manifest,
        "fuzzer": fuzzer,
        "guid": guid,
        "explainability": explainability,
        "scorecard": scorecard,
    }


def build_v12_scorecard(*, benchmark: dict[str, Any], v11_scorecard: dict[str, Any], persistence: dict[str, Any], contract_tests: dict[str, Any], sdk_manifest: dict[str, Any], fuzzer: dict[str, Any], guid: dict[str, Any], explainability: dict[str, Any]) -> dict[str, Any]:
    persistence_score = 100.0 if persistence.get("status") == "persistent_store_ready" else 55.0
    contract_score = float(contract_tests.get("pass_rate", 0) or 0) * 100
    sdk_score = float(sdk_manifest.get("coverage_ratio", 0) or 0) * 100
    fuzzer_score = float(fuzzer.get("pass_rate", 0) or 0) * 100
    guid_score = float((guid.get("finding_roundtrip") or {}).get("roundtrip_coverage", 0) or 0) * 100
    explain_score = float(explainability.get("pass_rate", 0) or 0) * 100
    score = round(
        float(v11_scorecard.get("overall_score", 0) or 0) * 0.20
        + float(benchmark.get("rule_recall", 0) or 0) * 100 * 0.05
        + float(benchmark.get("rule_precision", 0) or 0) * 100 * 0.05
        + persistence_score * 0.14
        + contract_score * 0.14
        + sdk_score * 0.10
        + fuzzer_score * 0.13
        + guid_score * 0.10
        + explain_score * 0.09,
        1,
    )
    return {
        "scorecard_version": "v0.12-code-hardening-and-production-readiness",
        "overall_score": score,
        "status": "code_hardening_pilot_ready" if score >= 90 else "needs_more_engineering_hardening",
        "items_tackled_from_v11_frontier": [
            "Persisted review/cache/event state with SQLite migrations and round-trip audit.",
            "Generated a dependency-light Python SDK from the contract-first API direction.",
            "Added no-network contract tests for review creation, retrieval, finding queries, and 404 behavior.",
            "Added deterministic property-style invariant fuzzing for the rule engine.",
            "Added IFC/BIM-style GUID mapping and finding-to-model round-trip audit.",
            "Added explainability linting across all generated findings.",
        ],
        "component_scores": {
            "v11_score": v11_scorecard.get("overall_score"),
            "persistence_score": round(persistence_score, 1),
            "contract_test_score": round(contract_score, 1),
            "sdk_contract_score": round(sdk_score, 1),
            "invariant_fuzzer_score": round(fuzzer_score, 1),
            "guid_roundtrip_score": round(guid_score, 1),
            "explainability_score": round(explain_score, 1),
        },
        "next_code_frontier": [
            "Replace no-network API harness with full FastAPI contract tests when API dependency is installed.",
            "Store SQLite migrations as numbered SQL files and add rollback strategy.",
            "Add a true BCF 3.0 XML/ZIP exporter for BIM coordination tools.",
            "Add optional Hypothesis tests for deeper property-based coverage.",
            "Add package publishing workflow and signed artifact checksums.",
        ],
    }
