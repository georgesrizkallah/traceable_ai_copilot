"""SARIF-like export for integrations.

SARIF is a familiar pattern in software QA. This simplified export makes the
product easier to connect to issue trackers, CI-like BIM validation, or design QA
pipelines without claiming full SARIF conformance.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

LEVEL_MAP = {"fail": "error", "warning": "warning", "info": "note"}


def findings_to_sarif_like(findings: list[dict[str, Any]], project: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "version": "2.1.0-inspired",
        "tool": {"name": "CodeTrace AI", "semanticVersion": "0.3.0-scaleup"},
        "project": project or {},
        "runs": [{
            "results": [
                {
                    "ruleId": f.get("rule_id"),
                    "level": LEVEL_MAP.get(str(f.get("status", "info")), "note"),
                    "message": {"text": f.get("message")},
                    "properties": {
                        "findingId": f.get("finding_id"),
                        "priority": f.get("priority"),
                        "riskScore": f.get("risk_score"),
                        "confidence": f.get("confidence"),
                        "clauseReference": f.get("clause_reference"),
                        "evidenceHash": f.get("evidence_hash"),
                    },
                    "locations": [{"physicalLocation": {"artifactLocation": {"uri": str((f.get("element") or {}).get("id", "project"))}}}],
                } for f in findings
            ]
        }]
    }


def write_sarif_like(findings: list[dict[str, Any]], out_path: str | Path, project: dict[str, Any] | None = None) -> Path:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(findings_to_sarif_like(findings, project), indent=2, ensure_ascii=False), encoding="utf-8")
    return path
