"""v0.12 contract test harness for API-like review behavior."""

from __future__ import annotations

from typing import Any

from .schema_contract import build_openapi_contract
from .trace_query import query_findings


class InMemoryReviewAPI:
    """Tiny no-network API harness used for deterministic contract tests."""

    def __init__(self, results: dict[str, Any]):
        self.results = {name: payload for name, payload in results.items() if not name.startswith("_")}

    def create_review(self, design_name: str) -> dict[str, Any]:
        if design_name not in self.results:
            return {"status_code": 404, "error": "design_not_found"}
        payload = self.results[design_name]
        return {"status_code": 201, "review_id": design_name, "body": payload}

    def get_review(self, review_id: str) -> dict[str, Any]:
        payload = self.results.get(review_id)
        if payload is None:
            return {"status_code": 404, "error": "review_not_found"}
        return {"status_code": 200, "review_id": review_id, "body": payload}

    def list_findings(self, review_id: str, query: str | None = None) -> dict[str, Any]:
        if review_id not in self.results:
            return {"status_code": 404, "error": "review_not_found"}
        subset = {review_id: self.results[review_id]}
        if query:
            body = query_findings(subset, query)
        else:
            body = {"match_count": len(self.results[review_id].get("findings", [])), "matches": self.results[review_id].get("findings", [])}
        return {"status_code": 200, "review_id": review_id, "body": body}


def _has_required_review_fields(payload: dict[str, Any]) -> bool:
    return {"project", "summary", "findings", "review_manifest"}.issubset(payload.keys())


def build_contract_test_report(results: dict[str, Any]) -> dict[str, Any]:
    contract = build_openapi_contract()
    api = InMemoryReviewAPI(results)
    case_names = [name for name in sorted(results) if not name.startswith("_")]
    tests = []
    if case_names:
        target = case_names[-1]
        created = api.create_review(target)
        tests.append({
            "name": "post_review_contract",
            "passed": created.get("status_code") == 201 and _has_required_review_fields(created.get("body", {})),
            "status_code": created.get("status_code"),
        })
        fetched = api.get_review(target)
        tests.append({
            "name": "get_review_contract",
            "passed": fetched.get("status_code") == 200 and _has_required_review_fields(fetched.get("body", {})),
            "status_code": fetched.get("status_code"),
        })
        listed = api.list_findings(target, "priority=P1")
        body = listed.get("body", {})
        tests.append({
            "name": "list_findings_query_contract",
            "passed": listed.get("status_code") == 200 and "match_count" in body and "matches" in body,
            "status_code": listed.get("status_code"),
            "match_count": body.get("match_count"),
        })
    missing = api.get_review("missing-review")
    tests.append({"name": "not_found_contract", "passed": missing.get("status_code") == 404, "status_code": missing.get("status_code")})
    pass_count = sum(1 for test in tests if test.get("passed"))
    return {
        "artifact": "api_contract_harness_v12",
        "contract_version": contract.get("info", {}).get("version"),
        "tests": tests,
        "pass_count": pass_count,
        "test_count": len(tests),
        "pass_rate": round(pass_count / max(1, len(tests)), 3),
        "status": "contract_tests_pass" if pass_count == len(tests) else "contract_tests_need_attention",
    }
