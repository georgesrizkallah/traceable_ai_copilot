"""Tiny BCF-like ZIP coordination exporter for semester demo purposes."""

from __future__ import annotations

import html
import zipfile
from pathlib import Path
from typing import Any


def _markup_xml(finding: dict[str, Any]) -> str:
    element = finding.get("element") or {}
    title = html.escape(str(finding.get("rule_name") or finding.get("rule_id")))
    priority = html.escape(str(finding.get("priority")))
    status = html.escape(str(finding.get("status")))
    rule_id = html.escape(str(finding.get("rule_id")))
    clause = html.escape(str(finding.get("clause_reference")))
    message = html.escape(str(finding.get("message")))
    etype = html.escape(str(element.get("type")))
    eid = html.escape(str(element.get("id")))
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Markup>
  <Topic>
    <Title>{title}</Title>
    <Priority>{priority}</Priority>
    <Labels>
      <Label>{status}</Label>
      <Label>{rule_id}</Label>
    </Labels>
    <ReferenceLink>{clause}</ReferenceLink>
  </Topic>
  <Comment>
    <VerbalStatus>Open</VerbalStatus>
    <Comment>{message}</Comment>
  </Comment>
  <RelatedElement type="{etype}" id="{eid}" />
</Markup>
'''


def write_bcf_like_zip(result: dict[str, Any], out_path: Path) -> dict[str, Any]:
    findings = result.get("findings", [])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("project.json", str(result.get("project", {})))
        for idx, finding in enumerate(findings, 1):
            folder = f"topic_{idx:03d}_{finding.get('finding_id', 'finding')}"
            zf.writestr(f"{folder}/markup.xml", _markup_xml(finding))
    return {"export_version": "v0.13-bcf-like-zip", "path": str(out_path), "topic_count": len(findings), "status": "bcf_like_zip_exported" if out_path.exists() else "export_failed"}
