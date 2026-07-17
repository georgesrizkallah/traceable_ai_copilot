"""Markdown and HTML report generation for traceable findings."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def build_markdown_report(
    design: dict[str, Any],
    findings: list[dict[str, Any]],
    *,
    assumptions: list[dict[str, Any]] | None = None,
    summary: dict[str, Any] | None = None,
    review_manifest: dict[str, Any] | None = None,
) -> str:
    project = design.get("project", {})
    name = project.get("name", "Unnamed project")
    code_profile = project.get("code_profile", "Unknown profile")
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    assumptions = assumptions or []
    summary = summary or _summary(findings)

    lines: list[str] = []
    lines.append("# Traceable Design-Risk Review Report")
    lines.append("")
    lines.append(f"**Project:** {name}")
    lines.append(f"**Building type:** {project.get('building_type', 'Unknown')}")
    lines.append(f"**Jurisdiction/profile:** {project.get('jurisdiction', 'Unknown')} / {code_profile}")
    lines.append(f"**Design stage:** {project.get('design_stage', 'Unknown')}")
    lines.append(f"**Generated:** {generated}")
    lines.append("")
    lines.append("> This report is generated from a demonstration rule profile. It is for early-stage design-risk review only and is not legal code-compliance certification.")
    lines.append("")
    # Design Basis of Review — declared basis, readiness, and the undeclared items
    from src.traceable_copilot.design_basis import (
        DISCLAIMER, FIELDS, GROUP_LABELS, basis_hash, validate_basis, _declared)
    basis = design.get("design_basis") or {}
    bv = (summary or {}).get("design_basis") or validate_basis(basis, design)
    lines.append("## Design Basis of Review")
    lines.append("")
    lines.append(f"- Review readiness score: **{bv.get('readiness_score', 0)}/100**")
    lines.append(f"- Basis completeness: **{int(100 * (bv.get('completeness') or 0))}%**")
    lines.append(f"- Design basis SHA-256: `{(bv.get('basis_sha256') or basis_hash(basis))[:16]}…`")
    if bv.get("missing_critical"):
        lines.append("- **Undeclared required items (review validity limited):** "
                     + ", ".join(x.replace("_", " ") for x in bv["missing_critical"]))
    lines.append("")
    declared = [(n, g) for n, g, _c in FIELDS if _declared(basis.get(n))]
    if declared:
        for group in GROUP_LABELS:
            items = [f"{n.replace('_', ' ')}: {basis[n]}" for n, g in declared if g == group]
            if items:
                lines.append(f"- *{GROUP_LABELS[group]}* — " + "; ".join(str(i) for i in items))
        lines.append("")
    lines.append(f"> {DISCLAIMER}")
    lines.append("")
    # Engineering Scope Matrix — the coverage declaration
    scope = design.get("_scope_matrix") or {}
    if scope.get("rows"):
        lines.append("## Engineering Scope Matrix")
        lines.append("")
        lines.append(scope.get("disclaimer", ""))
        lines.append("")
        if scope.get("warning_banner"):
            lines.append(f"> **{scope['warning_banner']}**")
            lines.append("")
        lines.append("| Discipline | Status | Reviewable now | Owner |")
        lines.append("|---|---|---|---|")
        for row in scope["rows"]:
            lines.append(f"| {row['discipline']} | {row['review_status']} | "
                         f"{row['reviewable_note']} | {row['reviewer_owner']} |")
        lines.append("")
        lines.append("### Scope limitations")
        lines.append("")
        for lim in scope.get("limitations", []):
            gaps = "; ".join(lim["known_gaps"]) if lim["known_gaps"] else ""
            miss = (" Missing inputs: " + ", ".join(lim["unavailable_inputs"]) + "."
                    if lim["unavailable_inputs"] else "")
            lines.append(f"- **{lim['discipline']}** ({lim['review_status']})"
                         + (f": {gaps}." if gaps else ".") + miss)
        lines.append("")
    # Engineering Assumption Register
    reg = design.get("_assumption_register") or {}
    if reg.get("entries"):
        from src.traceable_copilot.assumption_register import register_rollup
        roll = register_rollup(reg)
        lines.append("## Engineering Assumption Register")
        lines.append("")
        lines.append(f"{roll['total']} assumption(s) registered (content version "
                     f"`{roll['version']}`): {roll['unresolved']} unresolved, "
                     f"{len(roll['high_risk_unconfirmed'])} high-risk unconfirmed, "
                     f"{roll['rejected']} rejected. No result in this report is "
                     f"more certain than the assumptions beneath it; unconfirmed "
                     f"or contested assumptions have already reduced the linked "
                     f"findings' confidence.")
        lines.append("")
        lines.append("| ID | Discipline | Assumption | Type | Status | Confirmed | Severity if invalid |")
        lines.append("|---|---|---|---|---|---|---|")
        for e in reg["entries"]:
            lines.append(f"| {e['assumption_id']} | {e['discipline']} | "
                         f"{e['assumption_text']} | {e['assumption_type']} | "
                         f"{e['status']} | {'yes' if e['human_confirmed'] else 'no'} | "
                         f"{e['severity_if_invalid']} |")
        lines.append("")
    sg = design.get("_global_screening") or {}
    if sg.get("applicable"):
        lines.append("## Global Structural System Screening")
        lines.append("")
        lines.append("**Scope.** Conceptual coherence of the declared structural "
                     "system: system definition, gravity load-path continuity, "
                     "lateral stability concept, diaphragm statement, transfer "
                     "risk, design-action completeness, stability assumptions, "
                     "irregularity indicators and robustness basis.")
        lines.append("")
        lines.append(f"**Limitations.** {sg.get('limitation')}. Indicators are "
                     "declaration- and geometry-proxy based, never "
                     "stiffness-based; every screening finding requires human "
                     "structural review.")
        lines.append("")
        sysd = sg.get("system") or {}
        lines.append(f"**Inputs reviewed.** Gravity system: {sysd.get('gravity')}; "
                     f"lateral: {sysd.get('lateral')}; materials: "
                     f"{sysd.get('materials')}; diaphragm: {sysd.get('diaphragm')}; "
                     f"gravity path: {sg.get('gravity_path')}; transfer risk: "
                     f"{sg.get('transfer_risk')}; stability assumptions: "
                     f"{sg.get('stability_assumptions')}.")
        lines.append("")
        c = sg.get("counts") or {}
        lines.append(f"**Conceptual risks and missing data.** "
                     f"{c.get('high', 0)} High, {c.get('medium', 0)} Medium, "
                     f"{c.get('low', 0)} Low severity screening findings — "
                     f"itemised with the structural findings in this report "
                     f"(rule family STR-GLOBAL-*).")
        lines.append("")
        lines.append("**Recommended next steps.** Declare the undeclared system "
                     "components in the Design Basis; provide the extended "
                     "structural schema (storeys, vertical/lateral/transfer "
                     "elements) for path and regularity screening; commission "
                     "the global analysis this screening cannot replace.")
        lines.append("")
    gsc = design.get("_geotech_screening") or {}
    if gsc.get("applicable"):
        lines.append("## Geotechnical Report Completeness and Risk Screening")
        lines.append("")
        lines.append(f"**Completeness score: {int(100 * gsc.get('completeness_score', 0))}%** "
                     f"(applicable basis items declared). Report available: "
                     f"{'yes' if gsc.get('report_available') else 'NO'}; groundwater known: "
                     f"{'yes' if gsc.get('groundwater_known') else 'NO'}.")
        lines.append("")
        c = gsc.get("counts") or {}
        lines.append(f"{c.get('critical', 0)} Critical, {c.get('high', 0)} High, "
                     f"{c.get('medium', 0)} Medium screening findings (rule "
                     f"family GEO-*, itemised with the geotechnical findings).")
        if gsc.get("hazards_requiring_review"):
            lines.append("")
            lines.append("Hazard categories with no screened/addressed statement: "
                         + ", ".join(x.replace("_", " ")
                                     for x in gsc["hazards_requiring_review"]) + ".")
        lines.append("")
        lines.append(f"**Limitations.** {gsc.get('limitation')}. Absence of a "
                     "statement is treated as a gap, never as absence of the "
                     "hazard; adequacy of investigation scope is flagged for "
                     "professional judgment, not judged here.")
        lines.append("")
    tsc = design.get("_transport_screening") or {}
    if tsc.get("applicable"):
        lines.append("## Transportation and Site Access Screening")
        lines.append("")
        lines.append("**Scope.** Conceptual coverage of site access, driveway/"
                     "junction declarations, internal circulation, parking/"
                     "loading/drop-off basis, pedestrian-vehicle interface "
                     "(geometric conflict detection where polylines exist), "
                     "fire and emergency access, TIS requirement and "
                     "construction logistics.")
        lines.append("")
        c = tsc.get("counts") or {}
        lines.append(f"**Status.** Site access: {tsc.get('site_access')}; fire "
                     f"access: {tsc.get('fire_access')}; pedestrian conflicts "
                     f"(High): {tsc.get('pedestrian_conflicts')}; parking/"
                     f"loading/drop-off: {tsc.get('parking_loading_dropoff')}; "
                     f"TIS: {tsc.get('tis')}. Findings: {c.get('high', 0)} High, "
                     f"{c.get('medium', 0)} Medium, {c.get('low', 0)} Low "
                     f"(rule family TRA-*).")
        lines.append("")
        lines.append(f"**Assumptions and limitations.** {tsc.get('limitation')}. "
                     "Where a threshold does not exist in the selected profile "
                     "(e.g. TIS triggers), the requirement is flagged for "
                     "review — never determined. **Required specialist "
                     "follow-up:** a transportation engineer for trip "
                     "generation, junction capacity, swept paths and the TIS.")
        lines.append("")
    ex = (summary or {}).get("extraction") or {}
    if ex.get("objects"):
        lines.append("## Extraction Confidence and Human Confirmation")
        lines.append("")
        lines.append(f"> **{ex.get('trust_statement')}**")
        lines.append("")
        bc = ex.get("by_confidence") or {}
        lines.append(f"{ex['objects']} extracted object(s): "
                     f"{bc.get('high', 0)} high / {bc.get('medium', 0)} medium / "
                     f"{bc.get('low', 0)} low / {bc.get('unknown', 0)} unknown "
                     f"confidence. Human-reviewed: {ex.get('confirmed', 0)} "
                     f"confirmed, {ex.get('modified', 0)} modified, "
                     f"{ex.get('rejected', 0)} rejected. "
                     f"{len(ex.get('needs_confirmation') or [])} object(s) need "
                     f"confirmation; {ex.get('high_severity_on_unconfirmed', 0)} "
                     f"high-severity finding(s) currently rely on unconfirmed "
                     f"machine extraction. Ledger version `{ex.get('version')}`.")
        lines.append("")
        lines.append("Findings in this report are labelled by source "
                     "reliability: *human-confirmed* inputs (a reviewer "
                     "confirmed or corrected the extracted object), "
                     "*machine-extracted* inputs (unreviewed), *insufficient* "
                     "(low-confidence unconfirmed extraction — finding "
                     "confidence downgraded), or *rejected-source* (finding "
                     "invalidated pending correction).")
        lines.append("")
    wf = (summary or {}).get("review_workflow") or {}
    if wf.get("generated"):
        from src.traceable_copilot.reviewer_workflow import BOUNDARY_STATEMENT
        lines.append("## Review Action Register")
        lines.append("")
        lines.append(f"> **{BOUNDARY_STATEMENT}**")
        lines.append("")
        c = wf.get("counts") or {}
        lines.append(f"{wf['generated']} finding(s) generated · "
                     f"{c.get('open', 0)} open · {c.get('accepted', 0)} accepted "
                     f"· {c.get('rejected_false_positive', 0)} rejected (false "
                     f"positive) · {c.get('requires_information', 0)} require "
                     f"information · {c.get('assigned', 0) + c.get('in_progress', 0)} "
                     f"assigned/in progress · {c.get('resolved', 0)} resolved · "
                     f"{c.get('deferred', 0)} deferred · {c.get('closed', 0)} "
                     f"closed. Machine status and human review status are "
                     f"reported side by side below; the machine status never "
                     f"changes under review.")
        lines.append("")
        buckets = [("Open Findings", ("open",)),
                   ("Accepted Findings", ("accepted",)),
                   ("Rejected / False Positive Findings",
                    ("rejected_false_positive",)),
                   ("Resolved Findings", ("resolved", "closed")),
                   ("Required Information Items", ("requires_information",))]
        for title, states in buckets:
            fs = [f for f in findings
                  if f.get("current_review_status") in states]
            if not fs:
                continue
            lines.append(f"### {title}")
            lines.append("")
            for f in fs[:40]:
                extra = ""
                if "rejected" in states[0]:
                    extra = f" — reason: {f.get('reviewer_decision_reason', '?')}"
                elif "resolved" in states:
                    extra = f" — resolution: {f.get('resolution_note', '?')}"
                elif states[0] == "requires_information":
                    extra = f" — needs: {', '.join(f.get('missing_inputs') or f.get('required_inputs') or [])[:120]}"
                lines.append(f"- `{f.get('rule_id')}` @ "
                             f"{(f.get('element') or {}).get('id')} "
                             f"(machine: {f.get('original_status')}, severity "
                             f"{f.get('severity')}){extra}")
            lines.append("")
        log = [(f, h) for f in findings
               for h in f.get("decision_history") or []]
        if log:
            lines.append("### Reviewer Decision Log")
            lines.append("")
            for f, h in log[:60]:
                lines.append(f"- {h.get('timestamp') or 'n/a'} · "
                             f"{h.get('reviewer')} · `{f.get('rule_id')}` @ "
                             f"{(f.get('element') or {}).get('id')}: "
                             f"{h.get('previous_status')} → "
                             f"{h.get('new_status')}"
                             + (f" — {h.get('comment')}" if h.get("comment")
                                else ""))
            lines.append("")
    rd = design.get("_revision_delta") or {}
    if rd:
        from src.traceable_copilot.revision_delta import revision_delta_markdown
        lines.append(revision_delta_markdown(rd))
    if (summary or {}).get("include_assurance"):
        from .assurance_case import assurance_report_section
        lines.extend(assurance_report_section())
    ro = (summary or {}).get("remediation_options") or design.get(
        "_remediation_options")
    if ro and ro.get("options"):
        lines.append("## Design Option / Remediation Alternatives")
        lines.append("")
        lines.append(f"{len(ro['options'])} bounded remediation option(s) "
                     f"were synthesized deterministically and re-verified "
                     f"against their governing checks; "
                     f"{len(ro.get('refusals', []))} finding(s) were refused "
                     f"(no computable deterministic remediation). Cost, "
                     f"schedule and carbon figures are ranking proxies, not "
                     f"estimates. No option is final without human review.")
        lines.append("")
        lines.append("| Option | Front | Fixes | Change | Before → After | "
                     "Disruption | Status |")
        lines.append("|---|---|---|---|---|---|---|")
        for o in ro["options"][:20]:
            ba = o["before_after"]
            var = o["modified_design_variables"][0]
            lines.append(
                f"| {o['option_id']} | {o['pareto_front']} | "
                f"{', '.join(o['affected_findings'])} | "
                f"{var['element']}.{var['field']} | "
                f"{ba['before']} → {ba['after']} {ba['unit']} | "
                f"{o['estimated_design_disruption']} | {o['status']} |")
        pkg = (ro.get("bundles") or {}).get("recommended_package") or []
        if pkg:
            lines.append("")
            lines.append(f"Recommended compatible package (conflict-free, "
                         f"one option per finding): {', '.join(pkg)}. "
                         f"{len((ro.get('bundles') or {}).get('conflicts', []))} "
                         f"conflicting pair(s) flagged and excluded.")
        lines.append("")
    cp = design.get("_code_pack") or {}
    if cp.get("pack_id"):
        lines.append("## Active Code Pack")
        lines.append("")
        lines.append(f"Pack `{cp['pack_id']}` — {cp.get('authority')} "
                     f"{cp.get('code_family')} {cp.get('edition_year')}; "
                     f"license status **{cp.get('license_status')}**; source "
                     f"hash `{str(cp.get('source_document_hash'))[:16]}…`.")
        if cp.get("license_status") not in ("licensed", "authorized"):
            lines.append("")
            lines.append("> **DEMONSTRATION / NOT LICENSED CODE TEXT** — the "
                         "clause content this review ran against is "
                         "illustrative, is not the adopted code, and confers "
                         "no compliance status.")
        lines.append("")
    lines.append("## Executive risk summary")
    lines.append("")
    lines.append(f"- Fail: **{summary.get('fail', 0)}**")
    lines.append(f"- Warning: **{summary.get('warning', 0)}**")
    lines.append(f"- Info/data gaps: **{summary.get('info', 0)}**")
    lines.append(f"- Max risk score: **{summary.get('max_risk_score', 0)} / 100**")
    lines.append(f"- Total risk score: **{summary.get('total_risk_score', 0)}**")
    lines.append(f"- Priority counts: `{summary.get('by_priority', {})}`")
    lines.append("")

    if review_manifest:
        lines.append("## Audit manifest")
        lines.append("")
        lines.append(f"- Review ID: `{review_manifest.get('review_id')}`")
        lines.append(f"- Engine version: `{review_manifest.get('engine_version')}`")
        hashes = review_manifest.get('input_hashes', {})
        for key, value in hashes.items():
            lines.append(f"- {key}: `{value}`")
        lines.append("")

    if assumptions:
        lines.append("## Assumptions and model limitations")
        lines.append("")
        for a in assumptions:
            lines.append(f"- **{a.get('assumption_id')}** — {a.get('message')} Impact: {a.get('impact')}")
        lines.append("")

    if not findings:
        lines.append("## Findings")
        lines.append("")
        lines.append("No issues were flagged by the selected rule set.")
        return "\n".join(lines)

    lines.append("## Findings prioritized by risk")
    lines.append("")
    for finding in findings:
        status = str(finding.get("status", "info")).upper()
        elem = finding.get("element", {})
        lines.append(f"### {finding.get('finding_id')} — {finding.get('priority')} — {status}: {finding.get('rule_name')}")
        lines.append("")
        lines.append(f"**Element:** {elem.get('type')} `{elem.get('id')}`")
        lines.append(f"**Rule ID:** `{finding.get('rule_id')}`")
        lines.append(f"**Clause reference:** `{finding.get('clause_reference')}`")
        lines.append(f"**Risk score/confidence:** `{finding.get('risk_score')}` / confidence `{finding.get('confidence')}`")
        lines.append(f"**Evidence hash:** `{finding.get('evidence_hash')}`")
        lines.append(f"**Issue:** {finding.get('message')}")
        lines.append(f"**Measured value:** {finding.get('measured_value')} {finding.get('unit') or ''}".rstrip())
        lines.append(f"**Required value:** {finding.get('required_value')} {finding.get('unit') or ''}".rstrip())
        if finding.get("rationale"):
            lines.append(f"**Reasoning:** {finding.get('rationale')}")
        clause = finding.get("clause") or {}
        if clause:
            lines.append("")
            lines.append("**Retrieved clause evidence:**")
            lines.append(f"> {clause.get('reference')} — {clause.get('title')}: {clause.get('text')}")
            if clause.get("source_note"):
                lines.append(f"> Source note: {clause.get('source_note')}")
            lines.append(f"> Retrieval method: {clause.get('retrieval_method')}")
        remediation = finding.get("remediation") or {}
        if remediation:
            lines.append("")
            lines.append("**Remediation planning:**")
            lines.append(f"- Owner discipline: `{remediation.get('owner_discipline')}`")
            lines.append(f"- Estimated effort: `{remediation.get('estimated_effort')}`")
            lines.append(f"- Business impact: `{remediation.get('business_impact')}`")
            lines.append(f"- Recommended next step: {remediation.get('recommended_next_step')}")
        actions = finding.get("suggested_actions") or []
        if actions:
            lines.append("")
            lines.append("**Suggested corrective actions:**")
            for action in actions:
                lines.append(f"- {action}")
        evidence = finding.get("evidence") or {}
        if evidence:
            lines.append("")
            lines.append("**Structured evidence:**")
            for key, value in evidence.items():
                lines.append(f"- `{key}`: `{value}`")
        lines.append("")
    return "\n".join(lines)


def _summary(findings: list[dict[str, Any]]) -> dict[str, Any]:
    out = {"fail": 0, "warning": 0, "info": 0, "by_priority": {"P1": 0, "P2": 0, "P3": 0, "P4": 0}}
    for f in findings:
        out[str(f.get("status", "info"))] = out.get(str(f.get("status", "info")), 0) + 1
        p = str(f.get("priority", "P4"))
        out["by_priority"][p] = out["by_priority"].get(p, 0) + 1
    out["max_risk_score"] = max([float(f.get("risk_score", 0) or 0) for f in findings] or [0])
    out["total_risk_score"] = round(sum(float(f.get("risk_score", 0) or 0) for f in findings), 1)
    return out


def write_markdown_report(report_md: str, out_path: str | Path) -> Path:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report_md, encoding="utf-8")
    return path


def write_html_report(report_md: str, out_path: str | Path) -> Path:
    # Simple readable HTML without an external Markdown dependency.
    body = "\n".join(f"<p>{html.escape(line)}</p>" if line.strip() else "" for line in report_md.splitlines())
    page = f"""<!doctype html>
<html><head><meta charset='utf-8'><title>Traceable Review Report</title>
<style>body{{font-family:Arial,sans-serif;max-width:980px;margin:40px auto;line-height:1.5}}p{{margin:.35rem 0}}code{{background:#f3f3f3;padding:2px 4px}}blockquote{{border-left:4px solid #ddd;margin-left:0;padding-left:1rem;color:#555}}</style>
</head><body>{body}</body></html>"""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path
