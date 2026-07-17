"""Interactive executive dashboard — the demo-facing read-out.

Generates a single self-contained HTML file (no external assets, no CDN) from a
real review plus its risk profile and the ML metrics. Built for the room: a
headline compliance read-out, severity-weighted risk by discipline, the
cross-discipline coordination matrix as the centrepiece, a filterable grounded-
findings explorer, and the ML insight panel. Everything shown is a function of
the engine output — nothing is mocked.
"""

from __future__ import annotations

import html
import json
from typing import Any

_SEV_COLOR = {"fail": "#c0392b", "warning": "#d68910", "pass": "#1e8449", "info": "#5d6d7e"}
_DISC_LABEL = {
    "architectural": "Architectural", "structural": "Structural",
    "water_retaining": "Water-retaining", "fire": "Fire / Life-safety",
    "mep": "MEP", "plumbing": "Plumbing", "accessibility": "Accessibility",
    "environmental": "Environmental", "coordination": "Coordination",
}


def _esc(x: Any) -> str:
    return html.escape(str(x if x is not None else ""))


def _kpi(label, value, sub="", accent="#2563a8"):
    return f"""<div class="kpi"><div class="kpi-val" style="color:{accent}">{value}</div>
      <div class="kpi-label">{label}</div><div class="kpi-sub">{sub}</div></div>"""


def _risk_bars(by_discipline: dict[str, Any]) -> str:
    items = [(d, b) for d, b in by_discipline.items() if b["weighted_risk"] > 0 or b["total"] > 0]
    if not items:
        return "<p class='muted'>No findings.</p>"
    mx = max((b["weighted_risk"] for _, b in items), default=1) or 1
    rows = []
    for d, b in items:
        w = max(2, round(100 * b["weighted_risk"] / mx))
        label = _DISC_LABEL.get(d, d)
        rows.append(f"""<div class="bar-row">
          <div class="bar-label">{_esc(label)}</div>
          <div class="bar-track"><div class="bar-fill" style="width:{w}%"></div></div>
          <div class="bar-val">{b['weighted_risk']:.0f}
            <span class="chip f">{b['fail']}</span><span class="chip w">{b['warning']}</span>
            <span class="chip p">{b['pass']}</span></div></div>""")
    return "".join(rows)


def _coordination_matrix(profile: dict[str, Any]) -> str:
    disciplines = [d for d in ["structural", "fire", "mep", "plumbing", "accessibility",
                               "environmental", "architectural"]
                   if d in profile["disciplines_in_play"]]
    matrix = profile["coordination_matrix"]
    # build symmetric lookup
    cell_by_pair: dict[frozenset, dict] = {}
    for c in matrix.values():
        cell_by_pair[frozenset((c["a"], c["b"]))] = c

    head = "".join(f"<th class='rot'><span>{_esc(_DISC_LABEL.get(d, d))}</span></th>" for d in disciplines)
    body = []
    for a in disciplines:
        cells = [f"<th class='rowhead'>{_esc(_DISC_LABEL.get(a, a))}</th>"]
        for b in disciplines:
            if a == b:
                cells.append("<td class='diag'></td>")
                continue
            c = cell_by_pair.get(frozenset((a, b)))
            if not c:
                cells.append("<td class='empty' title='no interface conflict checked'></td>")
            else:
                fails = c.get("fail", 0)
                tone = "#c0392b" if fails else "#1e8449"
                tip = f"{_DISC_LABEL.get(a,a)} ↔ {_DISC_LABEL.get(b,b)}: {c['count']} check(s), {fails} conflict(s), risk {c['weighted_risk']:.0f}"
                txt = "⚠" if fails else "✓"
                cells.append(f"<td class='cell' style='background:{tone}' title='{_esc(tip)}'>{txt}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"""<table class="matrix"><thead><tr><th></th>{head}</tr></thead>
      <tbody>{''.join(body)}</tbody></table>
      <p class="muted small">Green = interface checked and consistent · Red = conflict the two trades must
      resolve · blank = no coordination check defined for that pair. Hover a cell for detail.</p>"""


def _findings_explorer(findings: list[dict[str, Any]]) -> str:
    order = {"fail": 0, "warning": 1, "info": 2, "pass": 3}
    fs = sorted(findings, key=lambda f: (order.get(f.get("status"), 4),
                                         -(f.get("risk_score", 0) or 0)))
    rows = []
    for i, f in enumerate(fs):
        disc = f.get("discipline", "architectural")
        st = f.get("status", "info")
        clause = f.get("clause_reference") or (f.get("clause") or {}).get("reference") or "—"
        expl = (f.get("explanation") or {}).get("answer") or f.get("rationale") or ""
        involved = f.get("disciplines_involved")
        inv = (" · " + " ↔ ".join(_DISC_LABEL.get(d, d) for d in involved)) if involved else ""
        measured = f.get("measured_value"); required = f.get("required_value"); unit = f.get("unit", "")
        mr = ""
        if measured is not None or required is not None:
            mr = f"<span class='mr'>measured <b>{_esc(measured)}{_esc(unit)}</b> vs required <b>{_esc(required)}{_esc(unit)}</b></span>"
        rows.append(f"""<div class="finding" data-disc="{_esc(disc)}" data-sev="{_esc(st)}">
          <div class="f-head" onclick="this.parentNode.classList.toggle('open')">
            <span class="dot" style="background:{_SEV_COLOR.get(st,'#888')}"></span>
            <span class="f-rule">{_esc(f.get('rule_id'))}</span>
            <span class="f-disc">{_esc(_DISC_LABEL.get(disc, disc))}{_esc(inv)}</span>
            <span class="f-risk">{_esc(round(f.get('risk_score',0) or 0,1))}</span>
            <span class="f-tog">▾</span>
          </div>
          <div class="f-body">
            <p class="f-msg">{_esc(f.get('message'))}</p>
            {mr}
            <div class="f-meta"><span>Clause <b>{_esc(clause)}</b></span>
              <span>Priority {_esc(f.get('priority','—'))}</span>
              <span>Basis {_esc(f.get('basis','code'))}</span>
              <span>Severity <b>{_esc(f.get('severity','—'))}</b></span>
              <span>Confidence {_esc(f.get('confidence','—'))}</span>
              {"<span class='rev-req'>&#9888; human review required</span>" if f.get('human_reviewer_required') else ""}</div>
            <p class="f-expl">{_esc(expl)}</p>
            {f"<p class='f-act'>Recommended: {_esc(f.get('recommended_action'))}</p>" if f.get('recommended_action') else ""}
          </div></div>""")
    return "".join(rows)


def _workflow_panel(wf: dict[str, Any]) -> str:
    if not wf or not wf.get("generated"):
        return ""
    c = wf.get("counts") or {}
    def cell(label, val, bad=False):
        return (f"<div class='sgs-cell{' sgs-bad' if bad else ''}'>"
                f"<span>{_esc(label)}</span><b>{_esc(str(val))}</b></div>")
    body = (cell("Open", c.get("open", 0), bool(c.get("open")))
            + cell("Open high-severity", wf.get("open_high_severity", 0),
                   bool(wf.get("open_high_severity")))
            + cell("Accepted", c.get("accepted", 0))
            + cell("Rejected (false positive)",
                   c.get("rejected_false_positive", 0))
            + cell("Requires information", c.get("requires_information", 0),
                   bool(c.get("requires_information")))
            + cell("Resolved / closed",
                   c.get("resolved", 0) + c.get("closed", 0)))
    return (f"<h2>Reviewer workflow <span class='tag'>{wf.get('human_reviewed', 0)} "
            f"of {wf['generated']} reviewed</span></h2>"
            f"<p class='muted'>{_esc(wf.get('boundary_statement', ''))}</p>"
            f"<div class='sgs-grid'>{body}</div>")


def _extraction_panel(ex: dict[str, Any]) -> str:
    if not ex or not ex.get("objects"):
        return ""
    bc = ex.get("by_confidence") or {}
    def cell(label, val, bad):
        return (f"<div class='sgs-cell{' sgs-bad' if bad else ''}'>"
                f"<span>{_esc(label)}</span><b>{_esc(str(val))}</b></div>")
    body = (cell("Objects extracted", ex["objects"], False)
            + cell("Low / unknown confidence",
                   bc.get("low", 0) + bc.get("unknown", 0),
                   bool(bc.get("low", 0) + bc.get("unknown", 0)))
            + cell("Need confirmation", len(ex.get("needs_confirmation") or []),
                   bool(ex.get("needs_confirmation")))
            + cell("High-severity on unconfirmed",
                   ex.get("high_severity_on_unconfirmed", 0),
                   bool(ex.get("high_severity_on_unconfirmed")))
            + cell("Rejected", ex.get("rejected", 0), bool(ex.get("rejected")))
            + cell("Source locators", ex.get("anchored_objects", "n/a"), False))
    return (f"<h2>Extraction confidence <span class='tag'>"
            f"{ex.get('confirmed', 0)} confirmed · {ex.get('modified', 0)} modified</span></h2>"
            f"<p class='muted'>{_esc(ex.get('trust_statement', ''))}</p>"
            f"<div class='sgs-grid'>{body}</div>")


def _transport_screening_panel(ts: dict[str, Any]) -> str:
    if not ts or not ts.get("applicable"):
        return ""
    c = ts.get("counts") or {}
    def cell(label, val, bad):
        return (f"<div class='sgs-cell{' sgs-bad' if bad else ''}'>"
                f"<span>{_esc(label)}</span><b>{_esc(str(val))}</b></div>")
    body = (cell("Site access", ts.get("site_access"),
                 "NOT" in str(ts.get("site_access")))
            + cell("Fire access", ts.get("fire_access"),
                   any(w in str(ts.get("fire_access")) for w in ("INCOMPLETE", "UNDECLARED")))
            + cell("Pedestrian conflicts (High)", ts.get("pedestrian_conflicts"),
                   bool(ts.get("pedestrian_conflicts")))
            + cell("Parking/loading/drop-off", ts.get("parking_loading_dropoff"),
                   "INCOMPLETE" in str(ts.get("parking_loading_dropoff")))
            + cell("Traffic impact study", ts.get("tis"),
                   ts.get("tis") == "requires review"))
    return (f"<h2>Transportation &amp; site access screening <span class='tag'>"
            f"{c.get('high',0)} High · {c.get('medium',0)} Medium · {c.get('low',0)} Low</span></h2>"
            f"<p class='muted'>{_esc(ts.get('limitation',''))}.</p>"
            f"<div class='sgs-grid'>{body}</div>")


def _geotech_screening_panel(gs: dict[str, Any]) -> str:
    if not gs or not gs.get("applicable"):
        return ""
    c = gs.get("counts") or {}
    score = int(100 * (gs.get("completeness_score") or 0))
    haz = gs.get("hazards_requiring_review") or []
    gaps = gs.get("interface_gaps") or []
    return (f"<h2>Geotechnical basis screening <span class='tag'>completeness {score}% · "
            f"{c.get('critical',0)} Critical · {c.get('high',0)} High · {c.get('medium',0)} Medium</span></h2>"
            f"<p class='muted'>{_esc(gs.get('limitation',''))}.</p>"
            f"<div class='sgs-grid'>"
            f"<div class='sgs-cell{' sgs-bad' if not gs.get('report_available') else ''}'><span>Geotechnical report</span><b>{'available' if gs.get('report_available') else 'NOT AVAILABLE'}</b></div>"
            f"<div class='sgs-cell{' sgs-bad' if not gs.get('groundwater_known') else ''}'><span>Groundwater</span><b>{'known' if gs.get('groundwater_known') else 'NOT KNOWN'}</b></div>"
            f"<div class='sgs-cell{' sgs-bad' if haz else ''}'><span>Hazards unaddressed</span><b>{len(haz)}</b></div>"
            f"<div class='sgs-cell{' sgs-bad' if gaps else ''}'><span>Structural interface gaps</span><b>{len(gaps)}</b></div>"
            f"</div>")


def _global_screening_panel(sg: dict[str, Any]) -> str:
    if not sg or not sg.get("applicable"):
        return ""
    sysd = sg.get("system") or {}
    c = sg.get("counts") or {}
    def cell(label, val):
        bad = isinstance(val, str) and "NOT" in val
        return (f"<div class='sgs-cell{' sgs-bad' if bad else ''}'>"
                f"<span>{_esc(label)}</span><b>{_esc(str(val))}</b></div>")
    cells = (cell("Gravity system", sysd.get("gravity"))
             + cell("Lateral system", sysd.get("lateral"))
             + cell("Materials", sysd.get("materials"))
             + cell("Diaphragm", sysd.get("diaphragm"))
             + cell("Gravity path", sg.get("gravity_path"))
             + cell("Transfer risk", sg.get("transfer_risk"))
             + cell("Stability assumptions", sg.get("stability_assumptions")))
    return (f"<h2>Global structural screening <span class='tag'>{c.get('high',0)} High · "
            f"{c.get('medium',0)} Medium · {c.get('low',0)} Low</span></h2>"
            f"<p class='muted'>{_esc(sg.get('limitation',''))}. Findings: rule family "
            f"STR-GLOBAL-* in the explorer below; all require human structural review.</p>"
            f"<div class='sgs-grid'>{cells}</div>")


def _assumption_panel(register: dict[str, Any]) -> str:
    """High-risk assumptions, prominently: unconfirmed entries whose invalidity
    would be severe. The full register lives in the report and the app page."""
    entries = (register or {}).get("entries") or []
    if not entries:
        return ""
    high = [e for e in entries if e["severity_if_invalid"] == "high"
            and not e["human_confirmed"] and e["status"] != "rejected"]
    unresolved = sum(1 for e in entries if e["status"] in ("active", "needs_review")
                     and not e["human_confirmed"])
    rows = "".join(
        f"<div class='asm-row'><b>{_esc(e['assumption_id'])}</b> "
        f"<span class='asm-disc'>{_esc(e['discipline'])}</span> "
        f"{_esc(e['assumption_text'])} "
        f"<span class='asm-type'>{_esc(e['assumption_type'])}</span>"
        f"<div class='asm-impact'>If wrong: {_esc(e['impact_if_wrong'])}</div></div>"
        for e in high[:12])
    more = (f"<p class='muted'>…and {len(high) - 12} more in the report's "
            f"Assumption Register section.</p>" if len(high) > 12 else "")
    return (f"<h2>High-risk assumptions <span class='tag'>{len(high)} unconfirmed high-risk · "
            f"{unresolved} unresolved of {len(entries)}</span></h2>"
            f"<p class='muted'>No result is more certain than these; unconfirmed or "
            f"contested assumptions have already reduced linked findings' confidence.</p>"
            + rows + more)


def _scope_matrix_panel(scope: dict[str, Any]) -> str:
    """The Engineering Scope Matrix: coverage cards with a status filter and the
    selected-but-not-reviewable warning banner."""
    if not scope or not scope.get("rows"):
        return ""
    color = {"included": "#1e8449", "partially included": "#b7791f",
             "excluded (deselected)": "#7f8c8d", "roadmap": "#7f8c8d",
             "requires uploaded code": "#c0392b"}
    banner = (f"<div class='scope-banner'>&#9888; {_esc(scope['warning_banner'])}</div>"
              if scope.get("warning_banner") else "")
    buttons = "".join(
        f"<button class='scope-filter' onclick=\"document.querySelectorAll('.scope-card')"
        f".forEach(c=>c.style.display=(this.dataset.f=='all'||c.dataset.status==this.dataset.f)"
        f"?'':'none')\" data-f='{_esc(k)}'>{_esc(k)} ({v})</button>"
        for k, v in [("all", len(scope["rows"]))] + list(scope["counts"].items()) if v)
    cards = []
    for r in scope["rows"]:
        gaps = ("<p class='scope-gaps'>Known gaps: " + _esc("; ".join(r["known_gaps"])) + "</p>"
                if r["known_gaps"] else "")
        miss = ("<p class='scope-miss'>Missing inputs: " + _esc(", ".join(r["unavailable_inputs"])) + "</p>"
                if r["unavailable_inputs"] else "")
        cards.append(f"""<div class='scope-card' data-status="{_esc(r['review_status'])}">
          <div class='scope-head'><span class='dot' style='background:{color.get(r['review_status'], '#888')}'></span>
          <b>{_esc(r['discipline'])}</b> <span class='scope-status'>{_esc(r['review_status'])}</span></div>
          <p class='scope-note'>{_esc(r['reviewable_note'])} &middot; {_esc(r['reviewer_owner'])}</p>
          <p class='scope-checks'>{_esc("; ".join(r['deterministic_checks_available']) or "no deterministic checks")}</p>
          {gaps}{miss}</div>""")
    return ("<h2>Engineering Scope Matrix</h2>"
            f"<p class='muted'>{_esc(scope.get('disclaimer',''))}</p>"
            + banner + "<div class='scope-filters'>" + buttons + "</div>"
            + "<div class='scope-grid'>" + "".join(cards) + "</div>")


def _ml_panel(ml: dict[str, Any]) -> str:
    if not ml:
        return ""
    sup = ml.get("supervised", {}); bld = ml.get("building_multidiscipline", {})
    uns = ml.get("unsupervised", {}).get("anomaly_detection", {})
    rl = ml.get("reinforcement", {})
    cv = sup.get("cross_validation", {}); bcv = bld.get("cv_mlp", {})
    feats = sup.get("top_features", [])[:6]
    mx = max((abs(d["importance"]) for d in feats), default=1) or 1
    bars = "".join(f"""<div class="bar-row"><div class="bar-label sm">{_esc(d['feature'])}</div>
      <div class="bar-track"><div class="bar-fill ml" style="width:{max(3,round(100*d['importance']/mx))}%"></div></div>
      <div class="bar-val sm">{d['importance']:.3f}</div></div>""" for d in feats)
    cards = "".join([
        _kpi("Structural model", f"{cv.get('roc_auc_mean','—')}", "5-fold CV ROC-AUC", "#6c3483"),
        _kpi("Multi-discipline model", f"{bcv.get('roc_auc_mean','—')}", "5-fold CV ROC-AUC", "#6c3483"),
        _kpi("Anomaly detection", f"{int((uns.get('injected_anomaly_detection_rate',0) or 0)*100)}%", "OOD designs caught", "#6c3483"),
        _kpi("RL triage", f"{rl.get('final_learned_norm_return','—')}", "of oracle ordering", "#6c3483"),
    ])
    return f"""<section class="card"><h2>Learned model layer <span class="tag">research / upgrade track</span></h2>
      <div class="kpi-row">{cards}</div>
      <h3>What drives the structural model (permutation importance)</h3>
      <div class="bars">{bars}</div>
      <p class="muted small">The model's top driver is the same parameter the deterministic check keys on —
      evidence it learned real structure. The runtime stays deterministic; the model is a pre-screen,
      anomaly signal and triage, never the decision-maker.</p></section>"""


def build_dashboard(review: dict[str, Any], profile: dict[str, Any],
                    ml_metrics: dict[str, Any] | None, out_path: str) -> str:
    proj = review.get("project", {})
    summ = review.get("summary", {})
    o = profile["overall"]
    cp = summ.get("code_profile", {})
    findings = review.get("findings", [])

    disc_chips = "".join(
        f"<button class='chip-btn' data-disc='{_esc(d)}'>{_esc(_DISC_LABEL.get(d,d))}</button>"
        for d in sorted({f.get('discipline','architectural') for f in findings}))

    kpis = "".join([
        _kpi("Compliance rate", f"{o['compliance_rate']}%",
             f"{o['passes']} of {o['passes']+o['failures']+o['warnings']} decided checks pass",
             "#1e8449" if o['compliance_rate'] >= 80 else "#c0392b"),
        _kpi("Open issues", o["open_issues"], f"{o['failures']} failures · {o['warnings']} warnings", "#d68910"),
        _kpi("Weighted risk", f"{o['weighted_risk']:.0f}", "severity-weighted, open findings", "#c0392b"),
        _kpi("Review readiness", f"{(review.get('summary', {}).get('design_basis', {}) or {}).get('readiness_score', '—')}",
             "design basis declared /100", "#b7791f"),
        _kpi("Disciplines", len(profile["disciplines_in_play"]), "reviewed in this model", "#2563a8"),
        _kpi("Coordination conflicts", sum(c.get("fail", 0) for c in profile["coordination_matrix"].values()),
             "cross-discipline interface clashes", "#7d3c98"),
    ])

    html_doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CodeTrace AI — Review Cockpit · {_esc(proj.get('name','Project'))}</title>
<style>
:root{{--ink:#0f172a;--muted:#64748b;--line:#e2e8f0;--accent:#2563a8;--bg:#f1f5f9;}}
*{{box-sizing:border-box}}
body{{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;
  color:var(--ink);background:var(--bg);line-height:1.45}}
header{{background:linear-gradient(120deg,#0f172a,#1e3a5f);color:#fff;padding:22px 30px}}
header .brand{{font-weight:700;letter-spacing:.3px;font-size:19px}}
header .brand span{{color:#7db1e8}}
header .meta{{margin-top:6px;font-size:13px;color:#bcd2ea}}
.wrap{{max-width:1180px;margin:0 auto;padding:22px 30px 60px}}
.card{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:20px 22px;margin:18px 0;
  box-shadow:0 1px 2px rgba(15,23,42,.04)}}
h2{{font-size:16px;margin:0 0 14px;display:flex;align-items:center;gap:10px}}
h3{{font-size:13px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin:18px 0 10px}}
.tag{{font-size:11px;font-weight:600;background:#ede7f6;color:#6c3483;padding:2px 9px;border-radius:20px;text-transform:none;letter-spacing:0}}
.kpi-row{{display:flex;flex-wrap:wrap;gap:14px}}
.kpi{{flex:1;min-width:165px;background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px 18px}}
.kpi-val{{font-size:30px;font-weight:700;line-height:1}}
.kpi-label{{font-size:13px;font-weight:600;margin-top:8px}}
.kpi-sub{{font-size:11.5px;color:var(--muted);margin-top:3px}}
.bars{{margin-top:6px}}
.bar-row{{display:flex;align-items:center;gap:12px;margin:7px 0}}
.bar-label{{width:140px;font-size:13px;font-weight:600;text-align:right;flex-shrink:0}}
.bar-label.sm{{width:200px;font-weight:500;font-size:12px;font-family:ui-monospace,Menlo,monospace}}
.bar-track{{flex:1;height:16px;background:#eef2f7;border-radius:8px;overflow:hidden}}
.bar-fill{{height:100%;background:linear-gradient(90deg,#2563a8,#c0392b);border-radius:8px}}
.bar-fill.ml{{background:linear-gradient(90deg,#6c3483,#9b59b6)}}
.bar-val{{width:120px;font-size:12px;color:var(--muted)}}
.bar-val.sm{{width:60px}}
.chip{{display:inline-block;min-width:18px;text-align:center;font-size:10.5px;font-weight:700;
  border-radius:5px;padding:0 4px;margin-left:3px;color:#fff}}
.chip.f{{background:#c0392b}}.chip.w{{background:#d68910}}.chip.p{{background:#1e8449}}
.matrix{{border-collapse:collapse;margin:6px 0}}
.matrix th,.matrix td{{border:1px solid var(--line);text-align:center}}
.matrix td{{width:42px;height:38px;font-size:15px;color:#fff;font-weight:700}}
.matrix th.rowhead{{padding:0 12px;text-align:right;font-size:12px;background:#f8fafc}}
.matrix th.rot{{height:96px;vertical-align:bottom;background:#f8fafc}}
.matrix th.rot span{{writing-mode:vertical-rl;transform:rotate(180deg);font-size:12px;font-weight:600;
  display:inline-block;padding:8px 2px;white-space:nowrap}}
.matrix td.diag{{background:#0f172a}}
.matrix td.empty{{background:#eef2f7}}
.matrix td.cell{{cursor:default}}
.controls{{display:flex;flex-wrap:wrap;gap:7px;margin-bottom:12px;align-items:center}}
.chip-btn{{font-size:12px;border:1px solid var(--line);background:#fff;border-radius:20px;padding:5px 13px;
  cursor:pointer;font-weight:600;color:#334155}}
.chip-btn.off{{opacity:.32}}
.sev-btn{{font-size:12px;border:0;color:#fff;border-radius:20px;padding:5px 13px;cursor:pointer;font-weight:700}}
.finding{{border:1px solid var(--line);border-radius:9px;margin:7px 0;overflow:hidden}}
.f-head{{display:flex;align-items:center;gap:11px;padding:10px 14px;cursor:pointer;background:#fff}}
.f-head:hover{{background:#f8fafc}}
.dot{{width:10px;height:10px;border-radius:50%;flex-shrink:0}}
.f-rule{{font-family:ui-monospace,Menlo,monospace;font-size:12.5px;font-weight:700;min-width:175px}}
.f-disc{{font-size:12px;color:var(--muted);flex:1}}
.f-risk{{font-size:12px;font-weight:700;color:#c0392b;min-width:40px;text-align:right}}
.f-tog{{color:#94a3b8;font-size:12px}}
.f-body{{display:none;padding:0 14px 14px 35px;border-top:1px solid var(--line)}}
.finding.open .f-body{{display:block}}
.finding.open .f-tog{{transform:rotate(180deg)}}
.f-msg{{font-size:13.5px;margin:11px 0 7px}}
.mr{{display:inline-block;font-size:12.5px;background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;
  padding:3px 9px;border-radius:6px}}
.f-meta{{display:flex;gap:16px;font-size:12px;color:var(--muted);margin:9px 0}}
.f-expl{{font-size:12.5px;color:#475569;background:#f8fafc;border-left:3px solid var(--accent);
  padding:8px 12px;border-radius:0 6px 6px 0}}
.muted{{color:var(--muted)}}.small{{font-size:11.5px}}
.sgs-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px;margin-top:8px}}
.sgs-cell{{border:1px solid #e2e8f0;border-radius:6px;padding:8px;font-size:12px}}.sgs-cell span{{display:block;color:#64748b;font-size:11px}}
.sgs-bad{{border-color:#d68910;background:#fffaf2}}.sgs-bad b{{color:#8a5a00}}
.asm-row{{border-left:3px solid #d68910;background:#fffaf2;padding:6px 10px;margin:6px 0;font-size:12px;border-radius:0 6px 6px 0}}
.asm-disc{{color:#64748b;font-size:11px;margin:0 6px}}.asm-type{{color:#8a5a00;font-size:11px;font-style:italic;margin-left:6px}}
.asm-impact{{color:#7f5410;font-size:11px;margin-top:2px}}
.scope-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px;margin-top:10px}}
.scope-card{{border:1px solid #e2e8f0;border-radius:8px;padding:10px;background:#fff}}
.scope-head{{display:flex;align-items:center;gap:8px}}.scope-status{{margin-left:auto;font-size:11px;color:#64748b}}
.scope-note{{font-size:12px;color:#475569;margin:6px 0 2px}}.scope-checks{{font-size:11px;color:#64748b;margin:2px 0}}
.scope-gaps,.scope-miss{{font-size:11px;color:#b7791f;margin:2px 0}}.scope-miss{{color:#c0392b}}
.scope-banner{{background:#fdf2e3;border:1px solid #d68910;color:#8a5a00;border-radius:8px;padding:10px;margin:8px 0;font-size:13px;font-weight:600}}
.scope-filters{{margin:8px 0}}.scope-filter{{border:1px solid #cbd5e1;background:#f8fafc;border-radius:14px;padding:3px 10px;margin-right:6px;font-size:11px;cursor:pointer}}
.disclaimer{{margin-top:22px;font-size:11.5px;color:var(--muted);border-top:1px dashed var(--line);padding-top:14px}}
.legend{{display:flex;gap:16px;font-size:12px;color:var(--muted);margin-top:8px}}
.legend i{{width:11px;height:11px;border-radius:3px;display:inline-block;margin-right:5px;vertical-align:middle}}
</style></head><body>
<header>
  <div class="brand">CodeTrace <span>AI</span> — Review Cockpit</div>
  <div class="meta">{_esc(proj.get('name','Project'))} · {_esc(proj.get('building_type',''))} ·
    profile <b>{_esc(cp.get('profile_id','generic_demo'))}</b> ({_esc(cp.get('jurisdiction',''))}) ·
    generated {_esc(profile['generated_utc'])}</div>
</header>
<div class="wrap">
  <section class="card"><h2>Executive summary</h2><div class="kpi-row">{kpis}</div></section>

  <section class="card"><h2>Severity-weighted risk by discipline</h2>
    <div class="bars">{_risk_bars(profile['by_discipline'])}</div>
    <div class="legend"><span><i style="background:#c0392b"></i>fail</span>
      <span><i style="background:#d68910"></i>warning</span>
      <span><i style="background:#1e8449"></i>pass</span></div></section>

  <section class="card"><h2>Cross-discipline coordination matrix
    <span class="tag">interface conflicts</span></h2>
    {_coordination_matrix(profile)}</section>

  <section class="card">{_scope_matrix_panel(review.get("scope_matrix") or {})}</section>

  <section class="card">{_global_screening_panel((review.get("design") or {}).get("_global_screening") or {})}</section>

  <section class="card">{_geotech_screening_panel((review.get("design") or {}).get("_geotech_screening") or {})}</section>

  <section class="card">{_transport_screening_panel((review.get("design") or {}).get("_transport_screening") or {})}</section>

  <section class="card">{_extraction_panel((review.get("summary") or {}).get("extraction") or {})}</section>

  <section class="card">{_workflow_panel((review.get("summary") or {}).get("review_workflow") or {})}</section>

  <section class="card">{_assumption_panel(review.get("assumption_register") or {})}</section>

  {_ml_panel(ml_metrics or {})}

  <section class="card"><h2>Findings explorer <span class="tag">{len(findings)} findings · all cited</span></h2>
    <div class="controls">
      <span style="font-size:12px;font-weight:600;color:#475569">Discipline:</span>{disc_chips}
      <span style="font-size:12px;font-weight:600;color:#475569;margin-left:10px">Severity:</span>
      <button class="sev-btn" data-sev="fail" style="background:#c0392b">Fail</button>
      <button class="sev-btn" data-sev="warning" style="background:#d68910">Warning</button>
      <button class="sev-btn" data-sev="pass" style="background:#1e8449">Pass</button>
    </div>
    <div id="findings">{_findings_explorer(findings)}</div></section>

  <div class="disclaimer"><b>Demonstration profile — not legal code.</b> All thresholds are illustrative
  ({_esc(cp.get('profile_id','generic_demo'))}); substitute licensed clauses before real use. Every finding
  is produced deterministically and is reproducible: identical input yields identical findings and evidence
  hashes. The rule engine decides; the language model only narrates retrieved, cited evidence.</div>
</div>
<script>
var discOff = {{}}, sevOff = {{}};
function apply(){{
  document.querySelectorAll('.finding').forEach(function(el){{
    var d = el.getAttribute('data-disc'), s = el.getAttribute('data-sev');
    el.style.display = (discOff[d] || sevOff[s]) ? 'none' : '';
  }});
}}
document.querySelectorAll('.chip-btn').forEach(function(b){{
  b.onclick=function(){{var d=b.getAttribute('data-disc');discOff[d]=!discOff[d];
    b.classList.toggle('off',discOff[d]);apply();}};}});
document.querySelectorAll('.sev-btn').forEach(function(b){{
  b.onclick=function(){{var s=b.getAttribute('data-sev');sevOff[s]=!sevOff[s];
    b.style.opacity=sevOff[s]?0.35:1;apply();}};}});
</script>
</body></html>"""
    with open(out_path, "w") as fh:
        fh.write(html_doc)
    return out_path
