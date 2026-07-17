"""Enterprise API and event-contract blueprint for CodeTrace AI v0.9.

The prototype already has a FastAPI demo. This module produces a richer platform
contract: productized endpoints, webhook events, permission scopes, and API
stability status. It is deliberately static and dependency-free so the incubator
package can show the enterprise architecture without needing a cloud account.
"""

from __future__ import annotations

from typing import Any


def build_enterprise_api_contract() -> dict[str, Any]:
    endpoints = [
        {"method": "POST", "path": "/v1/reviews", "purpose": "Create a traceable design-risk review from IFC/JSON input.", "scope": "review:write", "stability": "prototype"},
        {"method": "GET", "path": "/v1/reviews/{review_id}", "purpose": "Read review manifest, findings, assumptions, and exports.", "scope": "review:read", "stability": "stable_candidate"},
        {"method": "POST", "path": "/v1/reviews/{review_id}/human-decisions", "purpose": "Record accept, reject, waive, or recheck decisions without deleting findings.", "scope": "decision:write", "stability": "prototype"},
        {"method": "POST", "path": "/v1/design-diffs", "purpose": "Compare two design revisions and produce risk burn-down/delta evidence.", "scope": "review:write", "stability": "prototype"},
        {"method": "POST", "path": "/v1/rulepacks/compile", "purpose": "Compile high-level compliance DSL into executable policy objects.", "scope": "rulepack:write", "stability": "prototype"},
        {"method": "GET", "path": "/v1/rulepacks/{rulepack_id}/attestation", "purpose": "Return rulepack signature, reviewer status, source rights, and lifecycle state.", "scope": "rulepack:read", "stability": "stable_candidate"},
        {"method": "GET", "path": "/v1/tenants/{tenant_id}/portfolio-risk", "purpose": "Return portfolio-level risk analytics for authorized accounts.", "scope": "portfolio:read", "stability": "prototype"},
        {"method": "POST", "path": "/v1/webhooks", "purpose": "Register callbacks for review.completed, finding.opened, waiver.expiring, and rulepack.updated.", "scope": "webhook:write", "stability": "prototype"},
    ]
    webhooks = [
        {"event": "review.completed", "payload_contract": ["review_id", "tenant_id", "risk_summary", "manifest_hash"]},
        {"event": "finding.opened", "payload_contract": ["review_id", "finding_id", "rule_id", "priority", "element_id"]},
        {"event": "human_decision.recorded", "payload_contract": ["review_id", "finding_id", "decision", "reviewer", "timestamp"]},
        {"event": "waiver.expiring", "payload_contract": ["waiver_id", "finding_id", "expires_on", "owner"]},
        {"event": "rulepack.updated", "payload_contract": ["rulepack_id", "version", "signature", "effective_date"]},
    ]
    permission_scopes = sorted({e["scope"] for e in endpoints})
    return {
        "contract_version": "codetrace-enterprise-api-v0.9",
        "api_principles": [
            "Every review response includes a manifest hash and rulepack version.",
            "Findings are append-only; reviewer decisions are separate governance events.",
            "Rulepack updates are versioned and never silently change old review results.",
            "Enterprise connectors use scoped tokens and tenant-isolated project workspaces.",
        ],
        "endpoint_count": len(endpoints),
        "endpoints": endpoints,
        "webhook_count": len(webhooks),
        "webhooks": webhooks,
        "permission_scopes": permission_scopes,
        "production_gaps": [
            "Add real authentication provider and tenant-scoped storage.",
            "Generate formal OpenAPI schema from FastAPI implementation.",
            "Add webhook retry policy, idempotency keys, and signed outbound events.",
        ],
    }
