"""Per-review findings report (PDF).

Builds a shareable compliance report for a single reviewed drawing: project
header, summary, ingestion provenance, the annotated plan view, and one block
per finding with its cited clause, reasoning, measured-vs-required values, and
suggested fixes. Distinct from the project-level TECHNICAL_REPORT.pdf.
"""

from __future__ import annotations

import os
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

INK = colors.HexColor("#1f2933")
ACCENT = colors.HexColor("#2563a8")
LIGHT = colors.HexColor("#eef2f7")
RULE = colors.HexColor("#c7d2dd")
SEV = {"fail": colors.HexColor("#c0392b"), "warning": colors.HexColor("#c98a00"),
       "info": colors.HexColor("#2d7d46"), "pass": colors.HexColor("#2d7d46")}


def _styles():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle("Title2", parent=s["Title"], fontSize=18, textColor=INK, spaceAfter=2))
    s.add(ParagraphStyle("Sub2", parent=s["Normal"], fontSize=9.5, textColor=colors.HexColor("#5a6b7b")))
    s.add(ParagraphStyle("H", parent=s["Heading2"], fontSize=12, textColor=ACCENT, spaceBefore=12, spaceAfter=4))
    s.add(ParagraphStyle("Body2", parent=s["Normal"], fontSize=9.5, textColor=INK, alignment=TA_JUSTIFY, leading=13))
    s.add(ParagraphStyle("Lab", parent=s["Normal"], fontSize=8.5, textColor=ACCENT, fontName="Helvetica-Bold", spaceBefore=4))
    s.add(ParagraphStyle("Mono2", parent=s["Code"], fontSize=8, textColor=colors.HexColor("#444")))
    s.add(ParagraphStyle("Bul2", parent=s["Normal"], fontSize=9, textColor=INK, leading=12))
    s.add(ParagraphStyle("Cap2", parent=s["Normal"], fontSize=8, textColor=colors.HexColor("#5a6b7b")))
    return s


def build_findings_pdf(result: dict[str, Any], out_path: str, *, plan_png: str | None = None) -> str:
    s = _styles()
    story: list[Any] = []
    project = result.get("project", {})
    summary = result.get("summary", {})
    ingestion = result.get("ingestion", {})
    findings = result.get("findings", [])

    story.append(Paragraph(f"Compliance Review — {project.get('name', 'Drawing')}", s["Title2"]))
    story.append(Paragraph(
        f"Building type: {project.get('building_type','n/a')} · stage: {project.get('design_stage','n/a')} · "
        f"profile: {project.get('code_profile','demo')}", s["Sub2"]))
    story.append(Spacer(1, 8))

    # Summary chips as a table.
    srow = [["Failures", "Warnings", "Info", "Max risk", "Findings"],
            [str(summary.get("fail", 0)), str(summary.get("warning", 0)), str(summary.get("info", 0)),
             str(summary.get("max_risk_score", 0)), str(summary.get("finding_count", 0))]]
    t = Table(srow, colWidths=[3.2 * cm] * 5)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTSIZE", (0, 1), (-1, 1), 13), ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 1), (0, 1), SEV["fail"]),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("GRID", (0, 0), (-1, -1), 0.4, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)

    story.append(Paragraph("Ingestion provenance", s["H"]))
    story.append(Paragraph(
        f"Source format: <b>{ingestion.get('format','n/a')}</b> · confidence: "
        f"<b>{ingestion.get('confidence','n/a')}</b>. {ingestion.get('provenance','')}", s["Body2"]))
    for w in (ingestion.get("warnings") or [])[:4]:
        story.append(Paragraph(f"• {w}", s["Bul2"]))

    if plan_png and os.path.exists(plan_png):
        story.append(Paragraph("Plan view (findings overlaid)", s["H"]))
        img = Image(plan_png)
        tw = 16 * cm
        img.drawWidth = tw
        img.drawHeight = tw * img.imageHeight / img.imageWidth
        img.hAlign = "CENTER"
        story.append(img)
        story.append(Paragraph("Rooms and doors are shaded by the severity of their worst finding.", s["Cap2"]))

    story.append(Paragraph("Findings", s["H"]))
    if not findings:
        story.append(Paragraph("No findings were produced for this drawing.", s["Body2"]))
    for f in findings:
        sev = f.get("status", "info")
        clause = f.get("clause", {})
        expl = f.get("explanation", {})
        unit = f.get("unit") or ""
        head = f"<font color='#{SEV.get(sev, INK).hexval()[2:]}'><b>[{sev.upper()}]</b></font> {f.get('rule_name','')}"
        story.append(Paragraph(head, s["Body2"]))
        story.append(Paragraph(
            f"element {f.get('element',{}).get('type','')} {f.get('element',{}).get('id','')} · "
            f"priority {f.get('priority','–')} · risk {f.get('risk_score','–')}", s["Mono2"]))
        story.append(Paragraph("What was checked", s["Lab"]))
        story.append(Paragraph(f.get("message", ""), s["Body2"]))
        story.append(Paragraph(
            f"measured {f.get('measured_value','–')} {unit} vs required {f.get('required_value','–')} {unit}", s["Mono2"]))
        story.append(Paragraph("Cited clause", s["Lab"]))
        story.append(Paragraph(f"{clause.get('reference','–')} — {clause.get('title','')}. {clause.get('text','')}", s["Body2"]))
        if expl.get("answer"):
            story.append(Paragraph("Reasoning (grounded)", s["Lab"]))
            story.append(Paragraph(expl.get("answer", ""), s["Body2"]))
        actions = f.get("suggested_actions") or []
        if actions:
            story.append(Paragraph("Suggested fixes", s["Lab"]))
            story.append(ListFlowable([ListItem(Paragraph(a, s["Bul2"]), leftIndent=8) for a in actions],
                                      bulletType="bullet", leftIndent=10))
        story.append(Spacer(1, 6))
        story.append(Table([[""]], colWidths=[16.5 * cm],
                           style=TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, RULE)])))

    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Demonstration profile — thresholds are illustrative, not legal code, and this is not an "
        "official compliance determination. Findings are decided by a deterministic rule engine; "
        "AI narrates cited evidence and (for image inputs) proposes structure for the engine to check.",
        s["Cap2"]))

    SimpleDocTemplate(out_path, pagesize=A4, topMargin=1.5 * cm, bottomMargin=1.4 * cm,
                      leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                      title=f"CodeTrace AI review — {project.get('name','')}").build(story)
    return out_path
