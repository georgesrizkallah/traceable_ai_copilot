"""Issue-ticket export for design managers and QA workflows."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


def findings_to_tickets(findings: list[dict[str, Any]], project: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    project = project or {}
    tickets = []
    for f in findings:
        elem = f.get("element") or {}
        remediation = f.get("remediation") or {}
        tickets.append({
            "title": f"[{f.get('priority')}] {f.get('rule_name')} - {elem.get('id')}",
            "project": project.get("name", "Unnamed project"),
            "priority": f.get("priority"),
            "status": "Open",
            "owner_discipline": remediation.get("owner_discipline", "Architectural"),
            "rule_id": f.get("rule_id"),
            "clause_reference": f.get("clause_reference"),
            "element_type": elem.get("type"),
            "element_id": elem.get("id"),
            "risk_score": f.get("risk_score"),
            "confidence": f.get("confidence"),
            "description": f.get("message"),
            "recommended_next_step": remediation.get("recommended_next_step"),
            "evidence_hash": f.get("evidence_hash"),
        })
    return tickets


def write_ticket_csv(tickets: list[dict[str, Any]], out_path: str | Path) -> Path:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "title", "project", "priority", "status", "owner_discipline", "rule_id", "clause_reference",
        "element_type", "element_id", "risk_score", "confidence", "description", "recommended_next_step", "evidence_hash"
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in tickets:
            writer.writerow({field: row.get(field, "") for field in fields})
    return path
