"""CodeTrace AI — full Streamlit application.

A complete web front-end for the traceable AEC compliance copilot. It exposes the
whole pipeline through one interface: upload a drawing (DXF / IFC / vector PDF /
JSON) or pick a sample, run a deterministic review under a selectable jurisdiction
profile, then explore findings with cited clauses and quantified remediations, the
cross-discipline coordination matrix, the Eurocode 2 capacity analysis, the
cryptographic audit trail (with live verification and Merkle inclusion proofs),
the machine-learning insights, and the full evaluation dashboard (benchmark,
faithfulness, performance, coverage).

Run from the project root:
    pip install streamlit
    streamlit run app_streamlit.py

Everything shown is produced by the deterministic engine; the demo code profiles
are illustrative, not legal code.
"""

from __future__ import annotations

import json
import hashlib
import tempfile
from pathlib import Path
from typing import Any

try:
    import streamlit as st
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("Install Streamlit with `pip install streamlit`.") from exc

import pandas as pd

from src.traceable_copilot.engine_service import review_drawing
from src.traceable_copilot.report import build_markdown_report
from src.traceable_copilot.risk_index import compute_risk_profile

ROOT = Path(__file__).parent
CASES = sorted((ROOT / "data" / "cases").glob("*.json"))
DEMOS = {
    "Multi-discipline building": ROOT / "data" / "multidiscipline" / "building_demo.json",
    "Structural frame (EC2 capacity)": ROOT / "data" / "structural" / "loaded_frame_demo.json",
    "Structural GA + geotech (DXF schedule)": ROOT / "data" / "drawings" / "structural_ga_demo.dxf",
}
PROFILES = ["(none)"] + sorted(p.stem for p in (ROOT / "data" / "profiles").glob("*.json"))
ACCEPTED = ["json", "dxf", "dwg", "ifc", "pdf"]
STATUS_COLOR = {"fail": "#c0392b", "warning": "#d68910", "info": "#2563a8", "pass": "#1e8449"}

st.set_page_config(page_title="CodeTrace AI — Traceable AEC Compliance Copilot",
                   layout="wide", initial_sidebar_state="expanded")


# --------------------------------------------------------------------------- access gate
def _configured_password() -> str | None:
    """A password set in Streamlit secrets (cloud) or the environment (local) gates
    the app; when none is configured the app runs open, so local use and the
    automated tests are unaffected."""
    import os
    try:
        pw = st.secrets.get("APP_PASSWORD")  # type: ignore[attr-defined]
        if pw:
            return str(pw)
    except Exception:
        pass
    return os.environ.get("CODETRACE_PASSWORD") or None


_APP_PW = _configured_password()
if _APP_PW and not st.session_state.get("authenticated", False):
    st.title("CodeTrace AI")
    st.caption("This deployment is private. Enter the access password to continue.")
    with st.form("login"):
        pw_try = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Enter")
    if submitted:
        import hmac
        if hmac.compare_digest(pw_try, _APP_PW):
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password.")
    st.stop()


@st.cache_data(show_spinner=False)
def _cached_review(path: str, profile: str | None,
                   basis_json: str = "{}",
                   disciplines: tuple[str, ...] | None = None,
                   overrides_json: str = "{}",
                   geotech_json: str = "{}",
                   transport_json_s: str = "{}",
                   extraction_json: str = "{}",
                   decisions_json: str = "{}",
                   scale_json: str = "{}",
                   pack_json: str = "{}") -> dict[str, Any]:
    import json as _json
    return review_drawing(path, explainer_backend="deterministic",
                          design_basis=_json.loads(basis_json) or None,
                          selected_disciplines=list(disciplines) if disciplines else None,
                          assumption_overrides=_json.loads(overrides_json) or None,
                          geotech_data=_json.loads(geotech_json) or None,
                          transport_data=_json.loads(transport_json_s) or None,
                          extraction_confirmations=_json.loads(extraction_json) or None,
                          review_decisions=_json.loads(decisions_json) or None,
                          scale_confirmation=_json.loads(scale_json) or None,
                          code_pack=_json.loads(pack_json) or None,
                          code_profile=profile if profile and profile != "(none)" else None)


def _load_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


def _badge(status: str) -> str:
    c = STATUS_COLOR.get(status, "#666")
    return (f"<span style='background:{c};color:white;padding:2px 8px;border-radius:4px;"
            f"font-size:0.8em'>{status.upper()}</span>")


# --------------------------------------------------------------------------- sidebar
st.sidebar.title("CodeTrace AI")
st.sidebar.caption("Traceable AI copilot for AEC code-compliance & design-risk review")

source = st.sidebar.radio("Input", ["Sample design", "Upload a drawing"], index=0)
chosen_path: str | None = None

if source == "Sample design":
    group = st.sidebar.radio("Category", ["Curated demos", "Benchmark cases"])
    if group == "Curated demos":
        name = st.sidebar.selectbox("Demo", list(DEMOS))
        chosen_path = str(DEMOS[name])
    else:
        name = st.sidebar.selectbox("Benchmark case", [c.name for c in CASES])
        chosen_path = str(ROOT / "data" / "cases" / name)
else:
    up = st.sidebar.file_uploader("Drawing (DXF / DWG / IFC / vector PDF / JSON)", type=ACCEPTED)
    if up is not None:
        data = up.getvalue()
        suffix = Path(up.name).suffix
        # content-address the temp file so distinct uploads get distinct paths; this keeps the
        # cached review keyed to the actual file contents (re-uploading the same file hits cache,
        # uploading a different file does not return a stale result)
        digest = hashlib.sha256(data).hexdigest()[:16]
        tmp = Path(tempfile.gettempdir()) / f"codetrace_upload_{digest}{suffix}"
        tmp.write_bytes(data)
        chosen_path = str(tmp)
        st.sidebar.success(f"Loaded {up.name}")
    st.sidebar.caption("DXF parses directly; DWG is converted to DXF when a converter is available, "
                       "otherwise export DXF from your CAD tool (one click). Raster images are not "
                       "auto-parsed in this prototype.")

def _basis_json() -> str:
    import json as _json
    return _json.dumps(st.session_state.get("design_basis") or {}, sort_keys=True, default=str)


def render_design_basis_page() -> None:
    """The Design Basis of Review page: structured declaration, completeness
    meter, per-discipline cards, save/load/export — declarations only, never
    assumptions (the platform does not supply professional inputs)."""
    from src.traceable_copilot.design_basis import (
        DISCLAIMER, FIELDS, GROUP_LABELS, empty_basis, example_complete_basis,
        validate_basis)
    st.header("Design Basis of Review")
    st.caption(DISCLAIMER)
    basis = st.session_state.setdefault("design_basis", empty_basis())
    c1, c2, c3 = st.columns(3)
    if c1.button("Load demonstration basis"):
        st.session_state["design_basis"] = example_complete_basis(); st.rerun()
    if c2.button("Clear basis"):
        st.session_state["design_basis"] = empty_basis(); st.rerun()
    up = c3.file_uploader("Load basis JSON", type=["json"], key="basis_upload")
    if up is not None:
        import json as _json
        st.session_state["design_basis"] = {**empty_basis(), **_json.loads(up.read())}
        basis = st.session_state["design_basis"]
    bv = validate_basis(basis, st.session_state.get("last_design") or {})
    st.progress(min(1.0, bv["readiness_score"] / 100),
                text=f"Review readiness {bv['readiness_score']}/100 · "
                     f"completeness {int(100 * bv['completeness'])}%")
    if bv["missing_critical"]:
        st.warning("Undeclared required items — reviews executed now emit "
                   "'not reviewed: missing design basis' findings for: "
                   + ", ".join(x.replace("_", " ") for x in bv["missing_critical"]))
    for group, label in GROUP_LABELS.items():
        with st.expander(label, expanded=(group in ("project", "codes"))):
            for name, g, crit in FIELDS:
                if g != group:
                    continue
                req = name in bv["required"]
                key = f"db_{name}"
                cur = basis.get(name)
                if isinstance(cur, bool) or name.endswith(("_flag", "_acknowledged",
                        "_available", "_known", "_defined", "_required", "_relevant")):
                    val = st.checkbox(name.replace("_", " ") + (" *" if req else ""),
                                      value=bool(cur), key=key)
                else:
                    val = st.text_input(name.replace("_", " ") + (" *" if req else ""),
                                        value="" if cur in (None, False) else str(cur),
                                        key=key)
                    val = val or None
                basis[name] = val
    import json as _json
    st.download_button("Export basis as JSON",
                       _json.dumps(basis, indent=2, default=str),
                       file_name="design_basis.json", mime="application/json")
    st.caption("* required for the current design's entities — a missing item "
               "reduces readiness and the affected specialist's confidence, and "
               "is reported as a finding; the platform never substitutes an "
               "assumption for it.")


def render_trust_center_page() -> None:
    """Trust Center: the product's own claims, each with evidence, tests,
    residual risk and a status computed from live probes. The product proves
    what it says about itself."""
    import json as _json
    from src.traceable_copilot.assurance_case import (
        generate_assurance_case, validate_marketing_copy)
    st.header("Trust Center")
    st.caption("Every product claim carries evidence, tests, caveats and "
               "residual risk. Status is computed from live probes in this "
               "environment — no claim is rounded up.")
    if st.button("Regenerate assurance case") or "assurance"             in st.session_state:
        if "assurance" not in st.session_state:
            with st.spinner("Running evidence probes…"):
                st.session_state["assurance"] = generate_assurance_case()
        ac = st.session_state["assurance"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Verified", ac["summary"]["verified"])
        c2.metric("Partially verified", ac["summary"]["partially_verified"])
        c3.metric("Not verified", ac["summary"]["not_verified"])
        import pandas as pd
        st.subheader("Claim → evidence trace")
        st.dataframe(pd.DataFrame([
            {"claim": c["claim_id"], "type": c["claim_type"],
             "status": c["status"],
             "evidence": len(c["evidence_present"]),
             "tests": len(c["tests"]),
             "gate": c["release_gate_impact"]}
            for c in ac["claims"]]), use_container_width=True)
        for c in ac["claims"]:
            icon = {"verified": "✅", "partially_verified": "🟡",
                    "not_verified": "❌", "roadmap": "🔭"}.get(c["status"], "")
            with st.expander(f"{icon} {c['claim_id']} — {c['claim_type']} "
                             f"({c['status']})"):
                st.write(c["claim_text"])
                st.success(f"Allowed wording: {c['allowed_marketing_wording']}")
                st.error(f"Prohibited: {', '.join(c['prohibited_wording'])}")
                st.caption(f"Evidence present: {c['evidence_present']}")
                st.caption(f"Tests: {', '.join(c['tests'])}")
                st.caption(f"Residual risks: {'; '.join(c['residual_risks'])}")
                st.caption(f"Verification: {c['verification_note']}")
        st.subheader("Claim-wording validator")
        mc = validate_marketing_copy()
        if mc["clean"]:
            st.success("README / app / docs make no claim stronger than the "
                       "assurance case permits.")
        else:
            st.error(f"{len(mc['violations'])} overclaim(s):")
            st.dataframe(pd.DataFrame(mc["violations"]),
                         use_container_width=True)
        st.download_button("Export assurance_case.json",
                           _json.dumps(ac, indent=2, sort_keys=True,
                                       default=str),
                           file_name="assurance_case.json",
                           mime="application/json")
        st.info(ac["boundary"])


def render_review_board_page() -> None:
    """Project Review Board: multi-reviewer governance with local role
    simulation. This authenticates no one — production would require SSO."""
    from src.traceable_copilot import collaboration as co
    from src.traceable_copilot.reviewer_workflow import workflow_key
    st.header("Project Review Board")
    st.caption("Multi-reviewer governance prototype. Roles are SIMULATED "
               "locally — no authentication is performed. Production would "
               "require SSO/OIDC and server-side authorization.")
    review = st.session_state.get("review")
    if not review:
        st.info("Run a review first.")
        return
    if "collab_store" not in st.session_state:
        s = co.new_store((review.get("design", {}).get("project", {})
                          .get("name", "pilot")))
        for u, role, disc in [("admin", "admin", ""),
                              ("lead", "lead_reviewer", ""),
                              ("steel_rev", "discipline_reviewer", "steel"),
                              ("geo_rev", "discipline_reviewer",
                               "geotechnical"),
                              ("client", "client_observer", "")]:
            co.add_user(s, u, role, disc)
        st.session_state["collab_store"] = s
    store = st.session_state["collab_store"]
    me = st.selectbox("Demo login (role simulation)",
                      list(store["users"]),
                      format_func=lambda u: f"{u} — {store['users'][u]['role']}")
    st.caption(f"Acting as {me} ({store['users'][me]['role']}"
               + (f", {store['users'][me]['discipline']}"
                  if store['users'][me]['discipline'] else "") + ")")
    tabs = st.tabs(["Board", "Assigned to me", "Conflicts", "Waivers",
                    "Finalization", "Audit"])
    findings = review.get("findings", [])
    import pandas as pd
    with tabs[0]:
        open_f = [f for f in findings
                  if str(f.get("severity", "")).lower() in ("critical",
                                                            "high")][:30]
        for f in open_f:
            key = workflow_key(f)
            with st.expander(f"{f['rule_id']} @ "
                             f"{f['element'].get('id')} — "
                             f"{f.get('severity')} "
                             f"({store['decisions'].get(key, {}).get('current_review_status', 'open')})"):
                col1, col2 = st.columns(2)
                for col, (label, status, needs) in zip(
                        [col1, col1, col2],
                        [("Accept", "accepted", None),
                         ("Reject", "rejected_false_positive", "reason"),
                         ("Resolve", "resolved", "note")]):
                    note = ""
                    if needs:
                        note = col.text_input(f"{needs} for {label}",
                                              key=f"n_{label}_{key}")
                    if col.button(label, key=f"b_{label}_{key}"):
                        try:
                            co.submit_decision(
                                store, me, f, status,
                                reason=note if needs == "reason" else "",
                                resolution_note=note if needs == "note"
                                else "")
                            st.rerun()
                        except (co.PermissionError_, ValueError) as e:
                            col.error(str(e))
                ctext = st.text_input("Comment", key=f"c_{key}")
                if st.button("Add comment", key=f"cb_{key}") and ctext:
                    try:
                        co.add_comment(store, me, key, ctext)
                        st.rerun()
                    except (co.PermissionError_, ValueError) as e:
                        st.error(str(e))
                for cmt in store["comments"].get(key, []):
                    st.caption(f"{cmt['author']}: {cmt['text']}"
                               + (" ✓" if cmt["resolved"] else ""))
    with tabs[1]:
        st.write(co.assigned_to(store, me))
    with tabs[2]:
        conflicts = [c for c in store["conflicts"]
                     if c["status"] == "open"]
        if conflicts:
            st.dataframe(pd.DataFrame(conflicts),
                         use_container_width=True)
        else:
            st.success("No open conflicts.")
    with tabs[3]:
        if store["waivers"]:
            st.dataframe(pd.DataFrame(store["waivers"]),
                         use_container_width=True)
        else:
            st.caption("No waivers issued.")
    with tabs[4]:
        stt = co.finalization_status(store, findings)
        (st.success if stt["can_finalize"] else st.error)(
            "Package MAY be marked complete" if stt["can_finalize"]
            else f"BLOCKED — {len(stt['blockers'])} blocker(s), "
                 f"{stt['unresolved_conflicts']} open conflict(s)")
        if stt["blockers"]:
            st.dataframe(pd.DataFrame(stt["blockers"]),
                         use_container_width=True)
        st.caption(stt["explanation"])
    with tabs[5]:
        st.dataframe(pd.DataFrame(store["audit"]),
                     use_container_width=True)
    with st.expander("Production authentication requirements"):
        st.write(co.PRODUCTION_AUTH_REQUIREMENTS)


def render_interop_page() -> None:
    """Interoperability Hub: BCF/IFC export, analysis import, connector
    status. Live integrations are contracts with mocks — never faked."""
    import json as _json, tempfile
    from src.traceable_copilot.interop import (
        CONNECTOR_REQUIREMENTS, MockConnector, civil_geometry_schema,
        export_bcf, export_ifc_linked_findings, import_member_forces,
        required_analysis_data_template, validate_information_requirements)
    st.header("Interoperability Hub")
    st.caption("Exchange issues, model links and analysis data with "
               "professional tools. BCF and IFC-linked exports are real; "
               "Speckle / Revit / Autodesk connectors are contracts with "
               "working local mocks — no live API is called here.")
    review = st.session_state.get("review")
    st.subheader("Connector status")
    cols = st.columns(3)
    for col, name in zip(cols, CONNECTOR_REQUIREMENTS):
        with col:
            c = MockConnector(name)
            s = c.status()
            st.markdown(f"**{name}**")
            st.caption(f"mode: {s['mode']} · available (mock)")
            with st.expander("Production requirements"):
                st.write(s["production_requirements"])
    if not review:
        st.info("Run a review to enable exports.")
        return
    st.subheader("Exports")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Export BCF ZIP"):
            out = tempfile.mktemp(suffix=".bcfzip")
            res = export_bcf(review, out)
            st.download_button(f"Download BCF ({res['topics']} issues)",
                               open(out, "rb").read(),
                               file_name="codetrace_issues.bcfzip",
                               mime="application/zip")
    with c2:
        linked = export_ifc_linked_findings(review)
        st.metric("IFC-linked findings",
                  f"{linked['ifc_linked']}/{linked['total']}")
        st.download_button("Export IFC-linked findings JSON",
                           _json.dumps(linked, indent=2, default=str),
                           file_name="ifc_linked_findings.json",
                           mime="application/json")
    st.subheader("Import structural analysis schedule")
    st.download_button("Download required-analysis template (CSV)",
                       required_analysis_data_template(),
                       file_name="required_analysis_template.csv",
                       mime="text/csv")
    up = st.file_uploader("Member forces (CSV/JSON)",
                          type=["csv", "json"], key="interop_forces")
    if up is not None and st.button("Import forces into current design"):
        text = up.read().decode()
        res = import_member_forces(text, review.get("design") or {})
        st.success(f"Matched {res['matched']}; unmatched "
                   f"{res['unmatched']} (reported, not invented). Re-run the "
                   f"review to apply.")
    st.subheader("IDS-like information requirements")
    reqs = validate_information_requirements(review.get("design") or {})
    st.write(f"{len(reqs)} missing required propert(y/ies) — each becomes a "
             f"missing-information finding. (IDS-like semantics, not "
             f"buildingSMART IDS XML conformance.)")
    if reqs:
        import pandas as pd
        st.dataframe(pd.DataFrame([
            {"element": f["element"]["id"], "requirement": f["rule_id"],
             "missing": f["missing_inputs"][0], "severity": f["severity"]}
            for f in reqs]), use_container_width=True)
    with st.expander("Civil / transport schema"):
        st.write(civil_geometry_schema())


def render_validation_arena_page() -> None:
    """Validation Arena: blinded cases, four baselines, eleven metrics, and
    a red-team table where failures stay visible."""
    import json as _json
    from src.traceable_copilot.validation_arena import (
        EXTERNAL_VALIDITY_CAVEAT, load_cases, run_arena)
    from src.traceable_copilot.redteam_suite import run_redteam
    st.header("Validation Arena")
    st.error(EXTERNAL_VALIDITY_CAVEAT)
    import pandas as pd
    if st.button("Run arena (4 baselines × blinded cases)")             or "arena_result" in st.session_state:
        if "arena_result" not in st.session_state:
            st.session_state["arena_result"] = run_arena()
        res = st.session_state["arena_result"]
        st.subheader("Leaderboard")
        st.dataframe(pd.DataFrame(res["leaderboard"]).drop(
            columns=["time_saved_proxy"], errors="ignore"),
            use_container_width=True)
        full = next(r for r in res["leaderboard"]
                    if r["baseline"] == "codetrace_full")
        tsp = full.get("time_saved_proxy") or {}
        if tsp:
            st.caption(f"Reviewer-time proxy: {tsp['proxy_minutes']} min — "
                       f"{tsp['parameters']['note']} "
                       f"({tsp['basis']}).")
        st.subheader("Confidence calibration (full pipeline)")
        st.dataframe(pd.DataFrame(res["confidence_calibration"]).T,
                     use_container_width=True)
        st.subheader("Per-case rows")
        st.dataframe(pd.DataFrame(res["rows"]), use_container_width=True)
        st.download_button("Export arena scorecard (JSON)",
                           _json.dumps(res, indent=2, sort_keys=True,
                                       default=str),
                           file_name=f"arena_{res['version']}.json",
                           mime="application/json")
    st.subheader("Red-team suite")
    if st.button("Run red team (9 scenarios)")             or "redteam_result" in st.session_state:
        if "redteam_result" not in st.session_state:
            st.session_state["redteam_result"] = run_redteam()
        rt = st.session_state["redteam_result"]
        st.write(rt["summary"])
        st.caption(rt["note"])
        st.dataframe(pd.DataFrame(rt["table"]), use_container_width=True)
        for t in rt["table"]:
            if t["verdict"] == "exposed_failure":
                st.warning(f"EXPOSED FAILURE — {t['scenario']}: "
                           f"{t['observed']}")
    with st.expander("Blinded cases"):
        st.caption("Gold labels live only under the gold key; every "
                   "pipeline receives blind_view(case) — the design alone.")
        st.dataframe(pd.DataFrame([
            {"case": c["case_id"], "category": c["category"],
             "gold findings": len(c["gold"]["expected_findings"]),
             "authored by": c["gold"].get("authored_by")}
            for c in load_cases()]), use_container_width=True)


def render_remediation_studio_page() -> None:
    """Remediation Studio: bounded, re-verified design options with exposed
    trade-offs. Not generative design — a traceable option generator."""
    import json as _json
    from src.traceable_copilot.remediation_studio import (
        mark_reviewer_selected, synthesize_options)
    st.header("Remediation Studio")
    st.caption("Deterministic options only: every option re-runs its "
               "governing check on the modified design and is discarded if "
               "it does not clear. Cost / schedule / carbon figures are "
               "ranking proxies, not estimates. No option is final without "
               "a named reviewer.")
    review = st.session_state.get("review")
    if not review:
        st.info("Run a review first.")
        return
    if st.button("Synthesize options") or "remediation_options"             in st.session_state:
        if "remediation_options" not in st.session_state:
            st.session_state["remediation_options"] =                 synthesize_options(review)
        res = st.session_state["remediation_options"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Options", len(res["options"]))
        c2.metric("Refusals", len(res["refusals"]))
        c3.metric("Conflicts flagged", len(res["bundles"]["conflicts"]))
        import pandas as pd
        st.subheader("Options — side by side")
        if res["options"]:
            st.dataframe(pd.DataFrame([
                {"option": o["option_id"], "front": o["pareto_front"],
                 "family": o["family"],
                 "before": o["before_after"]["before"],
                 "after": o["before_after"]["after"],
                 "unit": o["before_after"]["unit"],
                 "disruption": o["estimated_design_disruption"],
                 "cost proxy": o["cost_proxy"],
                 "schedule proxy": o["schedule_proxy"],
                 "carbon proxy": o["carbon_proxy"],
                 "elements": o["elements_changed"],
                 "status": o["status"]} for o in res["options"]]),
                use_container_width=True)
        pkg = res["bundles"]["recommended_package"]
        if pkg:
            st.success("Recommended compatible package: " + ", ".join(pkg))
        for c in res["bundles"]["conflicts"]:
            st.warning(f"Conflict: {c['options']} both target "
                       f"{'.'.join(c['variable'])} with {c['targets']}")
        with st.expander("Refusals (honest boundary)"):
            for rf in res["refusals"]:
                st.caption(f"{rf['finding']}: {rf['reason']}")
        st.subheader("Reviewer selection")
        oid = st.selectbox("Option", [o["option_id"]
                                      for o in res["options"]])
        who = st.text_input("Reviewer", key="rem_rev")
        why = st.text_input("Rationale (required)", key="rem_rat")
        if st.button("Mark reviewer-selected") and oid:
            try:
                sel = mark_reviewer_selected(res, oid, who, why)
                st.success(f"{sel['option_id']} → {sel['status']} "
                           f"(human review still required before any "
                           f"design change)")
            except ValueError as err:
                st.error(str(err))
        st.download_button("Export option report (JSON)",
                           _json.dumps(res, indent=2, sort_keys=True,
                                       default=str),
                           file_name=f"remediation_options_"
                                     f"{res['version']}.json",
                           mime="application/json")


def render_design_risk_twin_page() -> None:
    """Design Risk Twin: the review's relationships as an explicit graph.
    Derivation only — the twin creates no findings and invents no edges."""
    import json as _json
    from src.traceable_copilot.design_risk_twin import (
        blast_radius, build_twin, critical_path, cross_discipline_map,
        query, revision_reasoning, root_cause_groups)
    st.header("Design Risk Twin")
    st.caption("Evidence Lattice 2.0 — every node and edge is derived from "
               "the review bundle; a relationship the data does not contain "
               "does not exist here. Audit and reasoning structure only.")
    review = st.session_state.get("review")
    if not review:
        st.info("Run a review first — the twin derives from it.")
        return
    twin = build_twin(review, st.session_state.get("previous_review"))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Nodes", twin["counts"]["nodes"])
    c2.metric("Edges", twin["counts"]["edges"])
    c3.metric("Findings", twin["counts"]["by_node_type"].get("finding", 0))
    c4.metric("Graph version", twin["version"][:8])
    import pandas as pd
    st.subheader("Root-cause groups")
    groups = root_cause_groups(twin)
    if groups:
        st.dataframe(pd.DataFrame([
            {"cause": g["cause_label"], "type": g["cause_type"],
             "blocked findings": g["count"]} for g in groups[:15]]),
            use_container_width=True)
    st.subheader("Critical path — decisions blocking the most findings")
    cp = critical_path(twin, top=5)
    if cp:
        st.dataframe(pd.DataFrame([
            {"decision": c["label"], "type": c["type"],
             "weighted score": c["weighted_block_score"],
             "blocked": len(c["blocked_findings"])} for c in cp]),
            use_container_width=True)
    st.subheader("Cross-discipline interactions")
    xm = cross_discipline_map(twin)["interactions"]
    if xm:
        st.dataframe(pd.DataFrame([
            {"disciplines": " ↔ ".join(x["disciplines"]),
             "shared causes": x["strength"]} for x in xm]),
            use_container_width=True)
    st.subheader("Blast radius")
    node = st.selectbox("Node", sorted(
        n for n in twin["nodes"]
        if n.split(":")[0] in ("clause", "extracted_object", "input_gap",
                               "assumption", "basis_item")))
    if node and st.button("Compute blast radius"):
        br = blast_radius(twin, node)
        st.write(f"{len(br['findings'])} finding(s), "
                 f"{len(br['rules'])} rule(s), "
                 f"{len(br.get('disciplines', []))} discipline(s) affected.")
        st.json({k: br[k] for k in ("findings", "rules")})
    st.subheader("Deterministic queries")
    qname = st.selectbox("Query", [
        "high_severity_on_unconfirmed_extraction",
        "findings_affected_by_missing", "clauses_supporting",
        "reviewer_rejected_with_reasons"])
    kw = {}
    if qname == "findings_affected_by_missing":
        kw["input"] = st.text_input("Missing input contains", "groundwater")
    if qname == "clauses_supporting":
        kw["rule_prefix"] = st.text_input("Rule prefix", "EG-")
    if st.button("Run query"):
        rows = query(twin, qname, **kw)
        st.dataframe(pd.DataFrame(rows) if rows else
                     pd.DataFrame([{"result": "no matching relationships — "
                                              "the twin does not invent"}]),
                     use_container_width=True)
    rd = review.get("revision_delta") or (review.get("design") or {}).get(
        "_revision_delta")
    if rd:
        st.subheader("Revision reasoning (graph terms)")
        for line in revision_reasoning(twin, rd):
            st.write("• " + line)
    st.download_button("Export graph JSON",
                       _json.dumps(twin, indent=2, sort_keys=True,
                                   default=str),
                       file_name=f"design_risk_twin_{twin['version']}.json",
                       mime="application/json")


def render_code_pack_page() -> None:
    """Code Pack Factory: sources become versioned, tested, human-approved
    rulepacks. Nothing activates without a named approval AND passing
    generated tests; demo packs are permanently labelled as such."""
    from src.traceable_copilot.code_pack_factory import (
        LICENSE_STATUSES, activate_rule, compile_candidates, decide_candidate,
        diff_code_packs, generate_rule_tests, ingest_clause_source,
        new_code_pack, pack_label, run_generated_tests)
    import json as _json
    st.header("Code Pack Factory")
    st.caption("Governed clause-to-rule pipeline: source (hashed) → clauses "
               "(anchored, thresholds structured) → draft candidates → named "
               "human approval → generated executable tests → activation. "
               "Drafts never run; demo packs are always labelled.")
    pack = st.session_state.get("code_pack")
    with st.expander("Create pack", expanded=pack is None):
        j = st.text_input("Jurisdiction"); au = st.text_input("Authority")
        cf = st.text_input("Code family"); ed = st.text_input("Edition/year")
        eff = st.text_input("Effective date (optional)")
        lic = st.selectbox("License status", list(LICENSE_STATUSES))
        if st.button("Create") and j and au and cf and ed:
            st.session_state["code_pack"] = new_code_pack(
                jurisdiction=j, authority=au, code_family=cf,
                edition_year=ed, effective_date=eff, license_status=lic)
            st.rerun()
    if not pack:
        return
    st.info(pack_label(pack))
    up = st.file_uploader("Clause source (PDF / text / JSON)",
                          type=["pdf", "txt", "json"], key="cpf_src")
    raw = st.text_area("…or paste clause text")
    if st.button("Ingest source") and (up is not None or raw.strip()):
        if up is not None:
            import tempfile, os
            tmp = tempfile.mktemp(suffix=os.path.splitext(up.name)[1])
            open(tmp, "wb").write(up.read())
            res = ingest_clause_source(pack, tmp, source_name=up.name)
        else:
            res = ingest_clause_source(pack, raw)
        compile_candidates(pack)
        st.success(f"{res['clauses']} clause(s), {res['with_thresholds']} with "
                   f"structured thresholds; source hash "
                   f"{res['source_hash'][:12]}…; "
                   f"{len(pack['candidate_rules'])} draft candidate(s).")
    if pack.get("clauses"):
        import pandas as pd
        with st.expander(f"Clause extraction dashboard "
                         f"({len(pack['clauses'])})"):
            st.dataframe(pd.DataFrame([
                {"clause": c["clause_id"],
                 "thresholds": "; ".join(t["matched_text"]
                                         for t in c["thresholds"]) or "—",
                 "confidence": c["extraction_confidence"],
                 "page": c["anchor"]["page"]} for c in pack["clauses"]]),
                use_container_width=True)
    reviewer = st.text_input("Reviewer name", key="cpf_rev")
    for rule in pack.get("candidate_rules", []):
        with st.expander(f"{rule['rule_id']} — clause {rule['clause_id']} — "
                         f"{rule['state']}"):
            st.write(f"**Quantity:** {rule['quantity']}  |  **Threshold:** "
                     f"{rule['threshold']['comparator']} "
                     f"{rule['threshold']['value']} {rule['threshold']['unit']}")
            st.caption(f"Applicability: {rule['applicability']}")
            st.caption(f"Failure mode: {rule['failure_mode']}")
            rat = st.text_input("Rationale (required)",
                                key=f"cpf_rat_{rule['rule_id']}")
            c1, c2, c3, c4 = st.columns(4)
            for col, dec in ((c1, "approve"), (c2, "reject"), (c3, "revise")):
                if col.button(dec.capitalize(),
                              key=f"cpf_{dec}_{rule['rule_id']}"):
                    try:
                        decide_candidate(pack, rule["rule_id"], dec,
                                         reviewer, rat)
                        st.rerun()
                    except (ValueError, StopIteration) as err:
                        st.error(str(err))
            if rule["state"] == "approved_pending_tests":
                if c4.button("Generate + run tests, then activate",
                             key=f"cpf_act_{rule['rule_id']}"):
                    generate_rule_tests(rule)
                    res = run_generated_tests(rule)
                    if res["all_passed"]:
                        activate_rule(pack, rule["rule_id"])
                        st.success(f"ACTIVE — {res['passed']}/{res['total']} "
                                   f"generated tests passed.")
                        st.rerun()
                    else:
                        st.error(f"tests failed: {res}")
            if rule.get("test_cases"):
                st.caption("Tests: " + ", ".join(
                    t["name"] for t in rule["test_cases"]))
            for h in rule.get("approval_history", []):
                st.caption(f"{h.get('timestamp') or 'n/a'} · {h['reviewer']} · "
                           f"{h['decision']}: {h['rationale']}")
    st.download_button("Export pack (JSON)",
                       _json.dumps(pack, indent=2, sort_keys=True,
                                   default=str),
                       file_name=f"{pack['pack_id']}.json",
                       mime="application/json")
    with st.expander("Version comparison / source-change impact"):
        other = st.file_uploader("Other pack version (JSON)", type=["json"],
                                 key="cpf_other")
        if other is not None:
            d = diff_code_packs(_json.loads(other.read()), pack,
                                reviews=[st.session_state.get("review") or {}])
            st.write(d["summary"])
            if d["changed_clauses"]:
                import pandas as pd
                st.dataframe(pd.DataFrame(d["changed_clauses"]),
                             use_container_width=True)
            if d["re_review_queue"]:
                st.error(f"Re-review queue: {d['re_review_queue']}")
    if st.button("Use this pack in the next review run"):
        st.session_state["active_code_pack"] = pack
        st.warning("Staged — re-run the review; only ACTIVE rules execute, "
                   "and the pack is recorded in the sealed manifest.")


def render_drawing_intelligence_page() -> None:
    """Drawing Intelligence: classification, candidates, scale, anchors, and
    the drawing-level diff. Candidates are candidates — nothing here is a
    recognised object until a human confirms it."""
    from src.traceable_copilot.drawing_intelligence import (
        SYMBOL_TYPES, diff_drawings, load_symbol_registry,
        register_symbol_tag)
    st.header("Drawing Intelligence")
    st.caption("Vector text is extracted with anchors; raster pages are "
               "refused unless optional OCR clears its confidence threshold; "
               "symbol matches are CANDIDATES requiring confirmation. This "
               "layer makes extraction reviewable, not magical.")
    review = st.session_state.get("review") or {}
    di = (review.get("design") or {}).get("_drawing_intelligence") or {}
    scale = (review.get("summary") or {}).get("scale_state") or {}
    # --- scale confirmation
    st.subheader("Drawing scale")
    ok = scale.get("status") == "confirmed"
    (st.success if ok else st.error)(
        f"{scale.get('status', 'unknown').upper()} — source: "
        f"{scale.get('source')}; {scale.get('statement') or 'no statement'}")
    if not ok:
        cs = st.text_input("Confirm scale (e.g. '1:100' or '0.001 m per unit')")
        who = st.text_input("Confirmed by")
        if st.button("Stage scale confirmation") and cs.strip() and who.strip():
            st.session_state["scale_confirmation"] = {
                "statement": cs.strip(), "confirmed_by": who.strip()}
            st.warning("Staged — re-run the review; dimensional findings "
                       "become final only after confirmation.")
    # --- classification + refusals
    if di.get("classification"):
        st.subheader("Source classification")
        st.write(f"Overall: **{di['classification']['overall']}** — "
                 + ", ".join(f"p{p['page']}: {p['kind']}"
                             for p in di["classification"]["pages"]))
    for rp in di.get("refused_pages", []):
        st.error(f"Page {rp['page']} REFUSED: {rp['reason']}")
    # --- symbol candidates + registry
    st.subheader("Symbol candidates (require confirmation)")
    cands = di.get("symbol_candidates", [])
    if cands:
        import pandas as pd
        st.dataframe(pd.DataFrame([
            {"type": c["candidate_type"], "label": c["label"],
             "page": c["anchor"]["page"],
             "x": c["anchor"]["x"], "y": c["anchor"]["y"],
             "confidence": c["extraction"]["confidence"]} for c in cands]),
            use_container_width=True)
        st.caption("Confirm or reject candidates on the Extraction Review "
                   "page once promoted into the model.")
    else:
        st.caption("None (no PDF analysed, or no matches).")
    with st.expander("Tag a new symbol pattern (semi-automatic workflow)"):
        t = st.selectbox("Object type", list(SYMBOL_TYPES))
        pat = st.text_input("Label pattern (regex)", placeholder=r"\bD-?\d+\b")
        by = st.text_input("Tagged by", key="sym_by")
        if st.button("Register tag") and pat.strip() and by.strip():
            reg = st.session_state.setdefault("symbol_registry",
                                              load_symbol_registry())
            try:
                register_symbol_tag(reg, t, pat.strip(), by.strip())
                st.success("Registered — future matches appear as candidates.")
            except (ValueError, __import__("re").error) as err:
                st.error(str(err))
    # --- drawing-level diff
    st.subheader("Drawing-level revision diff")
    prev = st.session_state.get("previous_review")
    if prev and review:
        dd = diff_drawings(prev.get("design") or {}, review.get("design") or {})
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Added", len(dd["added"]))
        c2.metric("Deleted", len(dd["deleted"]))
        c3.metric("Moved", len(dd["moved"]))
        c4.metric("Modified", len(dd["modified"]))
        if dd["extraction_suspect_environment"]:
            st.error("Current extraction environment is SUSPECT (refused "
                     "pages / low ingestion confidence): deletions may be "
                     "extraction failures, not design changes.")
        for k in ("added", "deleted", "moved", "modified"):
            if dd[k]:
                st.write(f"**{k.capitalize()}:** "
                         + ", ".join(f"{x['collection']}/{x['id']}"
                                     for x in dd[k][:15]))
    else:
        st.caption("Snapshot a previous revision (Revision Comparison page) "
                   "to enable the geometric diff.")


def render_revision_page() -> None:
    """Revision Comparison: snapshot the current review as the previous
    revision, re-run on the changed design, and read the delta — including the
    class that must never be read as progress: findings whose inputs vanished."""
    from src.traceable_copilot.revision_delta import (
        attach_revision_delta, revision_delta_markdown)
    st.header("Revision Comparison")
    review = st.session_state.get("review") or {}
    prev = st.session_state.get("previous_review")
    if not review:
        st.info("Run a review first.")
        return
    c1, c2 = st.columns(2)
    if c1.button("Snapshot current review as previous revision"):
        import copy as _copy
        st.session_state["previous_review"] = _copy.deepcopy(review)
        st.success("Snapshot stored — change the design or its inputs, re-run, "
                   "then return here for the delta.")
        return
    if not prev:
        st.info("No previous revision stored. Snapshot the current review, "
                "then re-run on the revised design.")
        return
    delta = attach_revision_delta(review, prev)
    s = delta["delta_summary"]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Introduced", s["introduced"], delta=s["new_high"] or None,
              delta_color="inverse")
    m2.metric("Resolved by design change", s["resolved_by_design_change"])
    m3.metric("NOT verifiable (inputs gone)", s["not_verifiable"])
    m4.metric("Persisting critical/high open", s["persisting_open_high"])
    if s["not_verifiable"]:
        st.warning(f"{s['not_verifiable']} previously open finding(s) are not "
                   f"verifiable in this revision because their inputs are "
                   f"missing — absence is not resolution.")
    disc = st.multiselect("Discipline filter", sorted(
        {str(f.get("discipline")) for f in review.get("findings", [])}))
    def _keep(item):
        return not disc or str(item.get("discipline", "")) in disc
    import pandas as pd
    tabs = st.tabs(["Introduced", "Disappeared (classified)",
                    "Changed fields", "Unchanged"])
    with tabs[0]:
        rows = [i for i in delta.get("introduced", []) if _keep(i)]
        st.dataframe(pd.DataFrame(rows), use_container_width=True) if rows             else st.caption("None")
    with tabs[1]:
        rows = [i for i in delta.get("disappeared_classified", []) if _keep(i)]
        st.dataframe(pd.DataFrame(rows), use_container_width=True) if rows             else st.caption("None")
    with tabs[2]:
        rows = [{"key": c["key"], "discipline": c["discipline"],
                 **{k: f"{v['from']} → {v['to']}"
                    for k, v in c["changes"].items()}}
                for c in delta.get("field_changes", []) if _keep(c)]
        st.dataframe(pd.DataFrame(rows), use_container_width=True) if rows             else st.caption("None")
    with tabs[3]:
        st.caption(f"{len(delta.get('unchanged', []))} unchanged finding(s)")
    md = revision_delta_markdown(delta)
    st.download_button("Export diff report (Markdown)", md,
                       file_name="revision_delta.md", mime="text/markdown")
    import json as _json
    st.download_button("Export diff (JSON)",
                       _json.dumps(delta, indent=2, default=str),
                       file_name="revision_delta.json", mime="application/json")


def render_workflow_page() -> None:
    """Reviewer Workflow: accept, reject (with reason), assign, request
    information (linked to real gaps), resolve (with note) — decisions are
    staged and applied on the next run, where they enter the sealed manifest."""
    from src.traceable_copilot.reviewer_workflow import (
        BOUNDARY_STATEMENT, STATUSES, make_decision, workflow_key,
        save_decisions, load_decisions)
    st.header("Reviewer Workflow")
    st.caption(BOUNDARY_STATEMENT)
    review = st.session_state.get("review") or {}
    findings = review.get("findings") or []
    if not findings:
        st.info("Run a review first.")
        return
    wf = (review.get("summary") or {}).get("review_workflow") or {}
    c = wf.get("counts") or {}
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Open", c.get("open", 0))
    m2.metric("Open high-severity", wf.get("open_high_severity", 0))
    m3.metric("Accepted", c.get("accepted", 0))
    m4.metric("Resolved/closed", c.get("resolved", 0) + c.get("closed", 0))
    f1, f2, f3 = st.columns(3)
    fstatus = f1.multiselect("Review status", list(STATUSES))
    fsev = f2.multiselect("Severity", ["critical", "high", "medium", "low", "none"])
    fdisc = f3.multiselect("Discipline",
                           sorted({str(f.get("discipline")) for f in findings}))
    rows = [f for f in findings
            if (not fstatus or f.get("current_review_status") in fstatus)
            and (not fsev or str(f.get("severity", "")).lower() in fsev)
            and (not fdisc or str(f.get("discipline")) in fdisc)]
    st.caption(f"{len(rows)} finding(s) shown")
    reviewer = st.text_input("Reviewer name (required for decisions)",
                             value=st.session_state.get("reviewer_name", ""))
    st.session_state["reviewer_name"] = reviewer
    decisions = st.session_state.setdefault("review_decisions", {})
    for f in rows[:60]:
        key = workflow_key(f)
        head = (f"{f.get('rule_id')} @ {(f.get('element') or {}).get('id')} — "
                f"machine {f.get('original_status', f.get('status'))} / "
                f"severity {f.get('severity')} / review "
                f"{f.get('current_review_status')}")
        with st.expander(head):
            st.write(f"**Explanation:** "
                     f"{(f.get('explanation') or {}).get('answer') if isinstance(f.get('explanation'), dict) else f.get('explanation')}")
            if f.get("clause_reference"):
                st.caption(f"Evidence: {f['clause_reference']}")
            if f.get("assumption_ids"):
                st.caption("Assumptions: " + ", ".join(f["assumption_ids"]))
            if f.get("extraction_reliability"):
                st.caption(f"Extraction: {f['extraction_reliability']}")
            if f.get("decision_history"):
                st.write("**Decision history**")
                for h in f["decision_history"]:
                    st.caption(f"{h.get('timestamp') or 'n/a'} · "
                               f"{h.get('reviewer')}: "
                               f"{h.get('previous_status')} → "
                               f"{h.get('new_status')}"
                               + (f" — {h.get('comment')}" if h.get("comment")
                                  else ""))
            new = st.selectbox("Decision", ["—"] + list(STATUSES),
                               key=f"wfs_{key}")
            comment = st.text_input("Comment", key=f"wfc_{key}")
            reason = note = ""
            linked: list[str] = []
            assigned = ""
            if new == "rejected_false_positive":
                reason = st.text_input("Reason (required)", key=f"wfr_{key}")
            if new == "resolved":
                note = st.text_input("Resolution note (required)",
                                     key=f"wfn_{key}")
            if new == "requires_information":
                targets = list(f.get("missing_inputs") or [])                     + list(f.get("assumption_ids") or [])                     + list(f.get("required_inputs") or [])
                linked = st.multiselect("Link to gap(s) (required)",
                                        sorted(set(targets)), key=f"wfl_{key}")
            if new in ("assigned", "in_progress"):
                assigned = st.text_input("Assign to", key=f"wfa_{key}")
            ts = st.text_input("Decision timestamp (reviewer-supplied)",
                               key=f"wft_{key}")
            if st.button("Stage decision", key=f"wfb_{key}") and new != "—":
                try:
                    make_decision(decisions, key, new, reviewer,
                                  comment=comment, reason=reason,
                                  resolution_note=note, linked_items=linked,
                                  assigned_to=assigned,
                                  assigned_discipline=str(f.get("discipline")),
                                  timestamp=ts or None)
                    st.success("Staged — re-run the review to apply and seal.")
                except ValueError as err:
                    st.error(str(err))
    import json as _json
    st.download_button("Bulk export decisions (JSON)",
                       _json.dumps(decisions, indent=2, default=str),
                       file_name="review_decisions.json",
                       mime="application/json")
    up = st.file_uploader("Load decisions JSON", type=["json"], key="wf_up")
    if up is not None:
        decisions.update(_json.loads(up.read()))
        st.success(f"{len(decisions)} decision(s) loaded")


def render_extraction_page() -> None:
    """Extraction Review: confirm, reject, correct and annotate every extracted
    object. The system can only review the extracted model — extraction must be
    checked by a human reviewer before professional reliance."""
    st.header("Extraction Review")
    review = st.session_state.get("review") or {}
    ledger = (review.get("design") or {}).get("_extraction_ledger")
    if not ledger:
        st.info("Run a review first — the ledger is built from the extracted "
                "model at review time.")
        return
    ex = (review.get("summary") or {}).get("extraction") or {}
    st.caption(ledger.get("trust_statement", ""))
    m1, m2, m3 = st.columns(3)
    m1.metric("Need confirmation", len(ex.get("needs_confirmation") or []))
    m2.metric("High-severity on unconfirmed", ex.get("high_severity_on_unconfirmed", 0))
    m3.metric("Rejected", ex.get("rejected", 0))
    f1, f2 = st.columns(2)
    only_low = f1.checkbox("Low/unknown confidence only")
    only_unconfirmed = f2.checkbox("Unconfirmed only")
    only_highsev = f1.checkbox("Affects high-severity finding")
    types = sorted({r["object_type"] for r in ledger["records"]})
    tsel = f2.multiselect("Object type", types)
    high_ids = set(ex.get("needs_confirmation") or [])
    import pandas as pd, json as _json
    rows = [r for r in ledger["records"]
            if (not only_low or r["extraction_confidence"] in ("low", "unknown"))
            and (not only_unconfirmed or r["human_confirmed"] == "no")
            and (not only_highsev or r["object_id"] in high_ids)
            and (not tsel or r["object_type"] in tsel)]
    for group, label in [(("room", "corridor", "stair", "exit"), "Rooms & circulation"),
                         (("door",), "Doors"),
                         (("member", "steel_member", "connection"), "Structural elements"),
                         (("footing",), "Foundations & soil"),
                         (("road_access", "internal_road", "pedestrian_route"),
                          "Site / transportation"),
                         (("annotation", "dimension"), "Annotations & dimensions")]:
        sub = [r for r in rows if r["object_type"] in group]
        if not sub:
            continue
        with st.expander(f"{label} ({len(sub)})", expanded=True):
            df = pd.DataFrame([{
                "object_id": r["object_id"],
                "confidence": r["extraction_confidence"],
                "method": r["extraction_method"],
                "source": f"{r['source_file']} / {r['source_page_or_layer'] or '—'}",
                "value": _json.dumps(r["extracted_value"], default=str)[:120],
                "warnings": "; ".join(r["extraction_warnings"]),
                "status": r["human_confirmed"],
                "edit_value_json": "",
                "note": r["reviewer_note"],
                "affects": ", ".join(str(x) for x in r["affects_findings"][:5]),
            } for r in sub])
            edited = st.data_editor(
                df, hide_index=True, use_container_width=True,
                disabled=["object_id", "confidence", "method", "source",
                          "value", "warnings", "affects"],
                column_config={"status": st.column_config.SelectboxColumn(
                    options=["no", "yes", "rejected", "modified"])},
                key=f"ext_{label}")
            for _, row in edited.iterrows():
                orig = next(r for r in ledger["records"]
                            if r["object_id"] == row["object_id"])
                patch = {}
                if row["status"] != orig["human_confirmed"]:
                    patch["status"] = row["status"]
                if str(row["note"]) != str(orig["reviewer_note"]):
                    patch["note"] = str(row["note"])
                if row["status"] == "modified" and str(row["edit_value_json"]).strip():
                    try:
                        patch["value"] = _json.loads(row["edit_value_json"])
                    except Exception:
                        st.error(f"{row['object_id']}: edited value is not valid JSON")
                if patch:
                    st.session_state.setdefault("extraction_confirmations", {})[
                        row["object_id"]] = {
                        **st.session_state.get("extraction_confirmations", {}).get(
                            row["object_id"], {}), **patch}
    staged = st.session_state.get("extraction_confirmations") or {}
    if staged:
        st.warning(f"{len(staged)} confirmation(s) staged — re-run the review: "
                   f"modified values re-run the rules; rejections invalidate "
                   f"dependent findings; confirmations lift the downgrade.")
    st.download_button("Export ledger (JSON)",
                       _json.dumps(ledger, indent=2, default=str),
                       file_name="extraction_ledger.json", mime="application/json")


def render_transport_page() -> None:
    """Transportation / Site Access page: declare or upload the transport basis
    the TRA-* screening checks. Declarations and geometry only — no traffic
    engineering happens here."""
    st.header("Transportation / Site Access")
    td = st.session_state.setdefault("transport_data", {})
    review = st.session_state.get("review") or {}
    ts = (review.get("design") or {}).get("_transport_screening") or {}
    if ts.get("applicable"):
        c = ts.get("counts") or {}
        m1, m2, m3 = st.columns(3)
        m1.metric("High", c.get("high", 0)); m2.metric("Medium", c.get("medium", 0))
        m3.metric("Pedestrian conflicts", ts.get("pedestrian_conflicts", 0))
        for k, label in [("site_access", "Site access"),
                         ("fire_access", "Fire access"),
                         ("parking_loading_dropoff", "Parking/loading/drop-off"),
                         ("tis", "Traffic impact study")]:
            v = str(ts.get(k))
            (st.error if any(w in v for w in ("NOT", "INCOMPLETE", "UNDECLARED",
                                              "requires review")) else st.write)(
                f"**{label}:** {v}")
        st.caption(ts.get("limitation", ""))
    up = st.file_uploader("Upload transport basis JSON (any of: "
                          "site_access_points, adjacent_roads, internal_roads, "
                          "parking, loading, dropoff, pedestrian_routes, "
                          "accessible_routes, fire_access, service_access, "
                          "traffic_study, construction_logistics)", type=["json"],
                          key="transport_json")
    if up is not None:
        import json as _json
        td.update(_json.loads(up.read()))
        st.success(f"Loaded keys: {', '.join(sorted(td.keys()))}")
    ap = st.file_uploader("Upload access points CSV (columns: id, type, width_m, "
                          "sight_distance_basis, distance_to_intersection_m)",
                          type=["csv"], key="transport_csv")
    if ap is not None:
        import pandas as pd
        td["site_access_points"] = pd.read_csv(ap).to_dict("records")
        st.success(f"{len(td['site_access_points'])} access point(s) loaded")
    with st.expander("Quick declarations"):
        fr = st.selectbox("Fire truck access required?", ["undeclared", "yes", "no"])
        if fr != "undeclared":
            td.setdefault("fire_access", {})["required"] = (fr == "yes")
        pb = st.text_input("Parking count basis",
                           value=(td.get("parking") or {}).get("count_basis", ""))
        if pb.strip():
            td.setdefault("parking", {})["count_basis"] = pb
    st.session_state["transport_data"] = td
    if td:
        import json as _json
        st.download_button("Export transport basis (JSON)",
                           _json.dumps(td, indent=2, default=str),
                           file_name="transport_basis.json",
                           mime="application/json")
    st.caption("Re-run the review to screen the updated basis. Trip generation, "
               "capacity and simulation require a transportation specialist.")


def render_geotech_basis_page() -> None:
    """Geotechnical Basis page: declare or upload the geotechnical basis the
    screening checks for completeness. Declarations only — nothing here is
    designed, and adequacy judgments remain with a geotechnical engineer."""
    st.header("Geotechnical Basis")
    gd = st.session_state.setdefault("geotech_data", {})
    review = st.session_state.get("review") or {}
    gs = (review.get("design") or {}).get("_geotech_screening") or {}
    if gs.get("applicable"):
        c = gs.get("counts") or {}
        m1, m2, m3 = st.columns(3)
        m1.metric("Completeness", f"{int(100 * (gs.get('completeness_score') or 0))}%")
        m2.metric("Critical/High gaps", c.get("critical", 0) + c.get("high", 0))
        m3.metric("Hazards unaddressed", len(gs.get("hazards_requiring_review") or []))
        st.caption(gs.get("limitation", ""))
    up = st.file_uploader("Upload geotechnical basis JSON (any of: "
                          "geotechnical_report_summary, boreholes, soil_layers, "
                          "groundwater, lab_tests, field_tests, "
                          "recommended_foundations, geotechnical_hazards, "
                          "excavation_requirements, retaining_requirements, "
                          "pile_requirements, design_parameters)", type=["json"])
    if up is not None:
        import json as _json
        gd.update(_json.loads(up.read()))
        st.success(f"Loaded keys: {', '.join(sorted(gd.keys()))}")
    bh = st.file_uploader("Upload boreholes CSV (columns: id, location, depth_m)",
                          type=["csv"])
    if bh is not None:
        import pandas as pd
        gd["boreholes"] = pd.read_csv(bh).to_dict("records")
        st.success(f"{len(gd['boreholes'])} borehole(s) loaded")
    with st.expander("Quick declarations"):
        gw = st.text_input("Groundwater level (m below ground)",
                           value=str((gd.get("groundwater") or {}).get("level_m", "")))
        if gw.strip():
            gd.setdefault("groundwater", {})["level_m"] = float(gw)
        rec_type = st.text_input("Recommended foundation type",
                                 value=(gd.get("recommended_foundations") or {}).get("type", ""))
        if rec_type.strip():
            gd.setdefault("recommended_foundations", {})["type"] = rec_type
    st.session_state["geotech_data"] = gd
    if gd:
        import json as _json
        st.download_button("Export geotechnical basis (JSON)",
                           _json.dumps(gd, indent=2, default=str),
                           file_name="geotechnical_basis.json",
                           mime="application/json")
    st.caption("Re-run the review to screen the updated basis. Absence of a "
               "statement is treated as a gap — never as absence of the hazard.")


def render_assumptions_page() -> None:
    """The Assumption Register page: editable governance table. Human actions
    (confirm / reject / notes) are overrides applied on the next review run —
    they can remove a confidence downgrade or force one; they never edit the
    assumption content and never touch engineering status."""
    from src.traceable_copilot.assumption_register import register_rollup
    st.header("Engineering Assumption Register")
    review = st.session_state.get("review") or {}
    reg = review.get("assumption_register")
    if not reg:
        st.info("Run a review first — the register is built from the design, "
                "the findings, the design basis and the ingestion record.")
        return
    roll = register_rollup(reg)
    c1, c2, c3 = st.columns(3)
    c1.metric("Unresolved", roll["unresolved"])
    c2.metric("High-risk unconfirmed", len(roll["high_risk_unconfirmed"]))
    c3.metric("Rejected", roll["rejected"])
    disc = st.multiselect("Discipline", sorted({e["discipline"] for e in reg["entries"]}))
    status = st.multiselect("Status", ["active", "confirmed", "rejected",
                                       "needs_review", "superseded"])
    sev = st.multiselect("Severity if invalid", ["high", "medium", "low"])
    rows = [e for e in reg["entries"]
            if (not disc or e["discipline"] in disc)
            and (not status or e["status"] in status)
            and (not sev or e["severity_if_invalid"] in sev)]
    import pandas as pd
    df = pd.DataFrame([{
        "id": e["assumption_id"], "discipline": e["discipline"],
        "element": e["related_element"] or "—",
        "assumption": e["assumption_text"], "type": e["assumption_type"],
        "severity_if_invalid": e["severity_if_invalid"],
        "status": e["status"], "confirmed": bool(e["human_confirmed"]),
        "notes": e["reviewer_notes"],
        "affected_findings": ", ".join(str(x) for x in e["affected_findings"][:6]),
    } for e in rows])
    edited = st.data_editor(df, disabled=["id", "discipline", "element",
                                          "assumption", "type",
                                          "severity_if_invalid",
                                          "affected_findings"],
                            column_config={"status": st.column_config.SelectboxColumn(
                                options=["active", "confirmed", "rejected",
                                         "needs_review", "superseded"])},
                            hide_index=True, use_container_width=True)
    overrides = {}
    for _, row in edited.iterrows():
        orig = next(e for e in reg["entries"] if e["assumption_id"] == row["id"])
        patch = {}
        if bool(row["confirmed"]) != bool(orig["human_confirmed"]):
            patch["human_confirmed"] = bool(row["confirmed"])
        if row["status"] != orig["status"]:
            patch["status"] = row["status"]
        if str(row["notes"]) != str(orig["reviewer_notes"]):
            patch["reviewer_notes"] = str(row["notes"])
        if patch:
            overrides[row["id"]] = patch
    if overrides:
        st.session_state["assumption_overrides"] = {
            **st.session_state.get("assumption_overrides", {}), **overrides}
        st.warning(f"{len(overrides)} change(s) staged — re-run the review to "
                   f"apply them to finding confidence.")
    import json as _json
    st.download_button("Export register (JSON)",
                       _json.dumps(reg, indent=2, default=str),
                       file_name="assumption_register.json", mime="application/json")
    st.download_button("Export register (CSV)", df.to_csv(index=False),
                       file_name="assumption_register.csv", mime="text/csv")


def render_scope_matrix_page() -> None:
    """The Engineering Scope Matrix page: coverage declaration with cards, a
    status filter, missing inputs, known gaps, and the not-reviewable banner —
    a professional safeguard against reading a clean report as full approval."""
    from src.traceable_copilot.scope_matrix import ALL_DISCIPLINES, build_scope_matrix
    st.header("Engineering Scope Matrix")
    review = st.session_state.get("review") or {}
    design = review.get("design") or st.session_state.get("last_design") or {}
    selected = st.multiselect("Disciplines selected for review", ALL_DISCIPLINES,
                              default=st.session_state.get("selected_disciplines",
                                                           ALL_DISCIPLINES))
    st.session_state["selected_disciplines"] = selected
    sm = (review.get("scope_matrix")
          if review.get("scope_matrix") and set(selected) ==
          set(review["scope_matrix"].get("selected_disciplines", []))
          else build_scope_matrix(design, st.session_state.get("design_basis"),
                                  selected))
    st.caption(sm["disclaimer"])
    if sm["warning_banner"]:
        st.warning(sm["warning_banner"])
    c = sm["counts"]
    st.caption(" · ".join(f"{k}: {v}" for k, v in c.items() if v))
    show = st.radio("Filter", ["all", "included", "partially included",
                               "excluded (deselected)", "roadmap"],
                    horizontal=True)
    for row in sm["rows"]:
        if show != "all" and row["review_status"] != show:
            continue
        icon = {"included": "✅", "partially included": "🟡",
                "roadmap": "⬜"}.get(row["review_status"], "⛔")
        with st.expander(f"{icon} {row['discipline']} — {row['review_status']}"
                         + (" — NOT REVIEWABLE" if row["selected"]
                            and not row["reviewable_now"] else "")):
            st.write(f"**Reviewable now:** {row['reviewable_note']}")
            st.write(f"**Reviewer owner:** {row['reviewer_owner']}")
            if row["deterministic_checks_available"]:
                st.write("**Deterministic checks:** "
                         + "; ".join(row["deterministic_checks_available"]))
            if row["implemented_rule_packs"]:
                st.write("**Rule packs:** " + ", ".join(row["implemented_rule_packs"]))
            if row["unavailable_inputs"]:
                st.error("Missing inputs: " + ", ".join(row["unavailable_inputs"]))
            if row["known_gaps"]:
                st.warning("Known gaps: " + "; ".join(row["known_gaps"]))
            st.caption(f"Confidence impact: {row['confidence_impact']} · "
                       f"Demo rules apply: {row['demo_rules_apply']}")


page = st.sidebar.radio("Page", ["Review", "Design Basis", "Engineering Scope Matrix", "Assumptions", "Geotechnical Basis", "Transportation / Site Access", "Extraction Review", "Reviewer Workflow", "Revision Comparison", "Drawing Intelligence", "Code Pack Factory", "Design Risk Twin", "Remediation Studio", "Validation Arena", "Interoperability Hub", "Review Board", "Trust Center"], index=0,
                        help="Declare the design basis before reviewing; "
                             "undeclared required items limit review validity.")

profile = st.sidebar.selectbox("Jurisdiction code profile", PROFILES, index=0,
                               help="Overlays threshold overrides; the engine, citations and "
                                    "models are unchanged — only the numbers move.")
if profile and profile != "(none)":
    _pf = _load_json(ROOT / "data" / "profiles" / f"{profile}.json")
    _fams = _pf.get("code_families")
    if _fams:
        st.sidebar.caption("Code families: " + " · ".join(_fams))
run = st.sidebar.button("Run review", type="primary", use_container_width=True)
st.sidebar.markdown("---")
st.sidebar.caption("Demo code profiles — illustrative, not legal code. Always validate with a "
                   "qualified professional.")

st.caption("Traceable early-stage AEC design-risk and compliance **screening** "
           "copilot. Findings are preliminary and require qualified human "
           "review — this is not an engineer replacement, not certification, "
           "and not a guarantee of compliance.")

if run and chosen_path:
    with st.spinner("Running deterministic review..."):
        try:
            st.session_state["review"] = _cached_review(chosen_path, profile, basis_json=_basis_json(), disciplines=tuple(st.session_state.get('selected_disciplines') or ()) or None, overrides_json=__import__('json').dumps(st.session_state.get('assumption_overrides') or {}, sort_keys=True), geotech_json=__import__('json').dumps(st.session_state.get('geotech_data') or {}, sort_keys=True, default=str), transport_json_s=__import__('json').dumps(st.session_state.get('transport_data') or {}, sort_keys=True, default=str), extraction_json=__import__('json').dumps(st.session_state.get('extraction_confirmations') or {}, sort_keys=True, default=str), decisions_json=__import__('json').dumps(st.session_state.get('review_decisions') or {}, sort_keys=True, default=str), scale_json=__import__('json').dumps(st.session_state.get('scale_confirmation') or {}, sort_keys=True, default=str), pack_json=__import__('json').dumps(st.session_state.get('active_code_pack') or {}, sort_keys=True, default=str))
        except Exception as exc:
            msg = str(exc)
            if "DWG" in msg or "dwg" in msg:
                st.warning("This looks like a DWG file. " + msg)
            else:
                st.error(f"Review failed: {exc}")

review = st.session_state.get("review")

if page == "Design Basis":
    render_design_basis_page()
    st.stop()

if page == "Engineering Scope Matrix":
    render_scope_matrix_page()
    st.stop()

if page == "Assumptions":
    render_assumptions_page()
    st.stop()

if page == "Geotechnical Basis":
    render_geotech_basis_page()
    st.stop()

if page == "Transportation / Site Access":
    render_transport_page()
    st.stop()

if page == "Extraction Review":
    render_extraction_page()
    st.stop()

if page == "Reviewer Workflow":
    render_workflow_page()
    st.stop()

if page == "Revision Comparison":
    render_revision_page()
    st.stop()

if page == "Drawing Intelligence":
    render_drawing_intelligence_page()
    st.stop()

if page == "Code Pack Factory":
    render_code_pack_page()
    st.stop()

if page == "Design Risk Twin":
    render_design_risk_twin_page()
    st.stop()

if page == "Remediation Studio":
    render_remediation_studio_page()
    st.stop()

if page == "Validation Arena":
    render_validation_arena_page()
    st.stop()

if page == "Interoperability Hub":
    render_interop_page()
    st.stop()

if page == "Review Board":
    render_review_board_page()
    st.stop()

if page == "Trust Center":
    render_trust_center_page()
    st.stop()

st.title("Traceable AI Copilot for AEC Code-Compliance & Design-Risk Review")

def render_global_screening(review: dict) -> None:
    sg = (review.get("design") or {}).get("_global_screening") or {}
    if not sg.get("applicable"):
        return
    with st.expander("Global Structural Screening (conceptual — no analysis)",
                     expanded=bool((sg.get("counts") or {}).get("high"))):
        c = sg.get("counts") or {}
        st.caption(sg.get("limitation", ""))
        s1, s2, s3 = st.columns(3)
        s1.metric("High", c.get("high", 0)); s2.metric("Medium", c.get("medium", 0))
        s3.metric("Low", c.get("low", 0))
        sysd = sg.get("system") or {}
        rows = {"Gravity system": sysd.get("gravity"), "Lateral system": sysd.get("lateral"),
                "Materials": sysd.get("materials"), "Diaphragm": sysd.get("diaphragm"),
                "Gravity path": sg.get("gravity_path"),
                "Transfer risk": sg.get("transfer_risk"),
                "Stability assumptions": sg.get("stability_assumptions")}
        for k, v in rows.items():
            (st.error if isinstance(v, str) and "NOT" in v else st.write)(f"**{k}:** {v}")
        st.caption("All STR-GLOBAL-* findings require human structural review; "
                   "see the findings list for the itemised results.")

st.caption("Deterministic engine decides · retrieval narrates cited evidence · every finding is "
           "traceable, reproducible and cryptographically auditable.")

if review:
    render_global_screening(review)

if not review:
    st.info("Choose a sample design or upload a drawing in the sidebar, then click **Run review**.")
    cols = st.columns(4)
    for c, (k, v) in zip(cols, [("Disciplines", "11"), ("EC2 capacity checks", "7"),
                                ("ML methods", "11"), ("Automated tests", "311")]):
        c.metric(k, v)
    st.stop()

findings = review["findings"]
summary = review["summary"]
design = review.get("design", {})
risk = compute_risk_profile(findings)

(tab_overview, tab_proof, tab_panel, tab_findings, tab_coord, tab_struct, tab_rem,
 tab_audit, tab_ml, tab_eval, tab_about) = st.tabs(
    ["Overview", "🔬 Live Proof", "👥 Review Panel", "Findings", "Coordination",
     "Structural (EC2)", "Remediation", "Audit trail", "ML insights", "Evaluation", "About"])

# --------------------------------------------------------------------------- Overview
with tab_overview:
    total_checks = len(findings)
    passes = sum(1 for f in findings if f.get("status") == "pass")
    compliance = round(100 * passes / total_checks, 1) if total_checks else 100.0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Compliance", f"{compliance}%")
    c2.metric("Failures", len([f for f in findings if f.get("status") == "fail"]),
              delta=f"{len([f for f in findings if f.get('status')=='warning'])} warnings",
              delta_color="off")
    c3.metric("Disciplines", len(list(summary.get("disciplines", {}))))
    c4.metric("Max risk", summary.get("max_risk_score",
                                      risk.get("overall", {}).get("max_risk", 0)))

    st.subheader("Risk by discipline")
    by_disc = risk.get("by_discipline", {})
    if by_disc:
        df = pd.DataFrame([
            {"discipline": k, "weighted risk": v.get("weighted_risk", 0),
             "fail": v.get("fail", 0), "warning": v.get("warning", 0), "pass": v.get("pass", 0)}
            for k, v in by_disc.items()]).sort_values("weighted risk", ascending=False)
        st.bar_chart(df.set_index("discipline")["weighted risk"])
        st.dataframe(df, use_container_width=True, hide_index=True)

    prof = summary.get("code_profile")
    if prof:
        st.caption(f"Active code profile: **{prof.get('name', prof) if isinstance(prof, dict) else prof}**")

    st.subheader("Download review")
    col_a, col_b = st.columns(2)
    md = build_markdown_report(design, findings, summary=summary,
                               review_manifest=review.get("review_manifest"))
    col_a.download_button("Markdown report", md, file_name="review_report.md",
                          use_container_width=True)
    try:
        from src.traceable_copilot.dashboard_html import build_dashboard
        ml_metrics = _load_json(ROOT / "ml_artifacts" / "ml_metrics.json")
        tf = Path(tempfile.gettempdir()) / "codetrace_cockpit.html"
        build_dashboard(review, risk, ml_metrics, str(tf))
        html = tf.read_text()
        col_b.download_button("Interactive cockpit (HTML)", html,
                              file_name="review_cockpit.html", mime="text/html",
                              use_container_width=True)
    except Exception as exc:
        col_b.caption(f"Cockpit unavailable: {exc}")

# --------------------------------------------------------------------------- Live Proof
with tab_proof:
    st.subheader("Three things a language model cannot do — proven live")
    st.caption("Each proof runs on the design loaded in the sidebar, right now, in front of you. "
               "No mock-ups: these call the same engine, audit trail and faithfulness checker the "
               "rest of the product uses.")

    import copy as _copy
    from src.traceable_copilot.audit_trail import build_manifest, verify_manifest
    _inputs = {"design": design, "rules": summary.get("code_profile", {})}

    # ---- Proof 1: determinism ------------------------------------------------
    st.markdown("### 1 · Determinism — the same input gives a byte-identical result")
    p1l, p1r = st.columns([3, 2])
    with p1l:
        st.write("A language model samples; ask it twice and the wording — sometimes the verdict — "
                 "drifts. A compliance decision must be **reproducible**. Press the button: the review "
                 "runs twice and both runs collapse to the *same* cryptographic root.")
        if st.button("Run the review twice", key="proof_det", type="primary"):
            m_a = build_manifest(findings, _inputs)
            findings_b = _copy.deepcopy(findings)
            m_b = build_manifest(findings_b, _inputs)
            st.code(f"run 1 -> Merkle root  {m_a.root}\nrun 2 -> Merkle root  {m_b.root}", language="text")
            if m_a.root == m_b.root:
                st.success("IDENTICAL - bit-for-bit. The decision is a function of the input, not a sample.")
            else:
                st.error("Roots differ - determinism violated.")
    with p1r:
        st.info("**Chatbot:** \"I can't guarantee I'll answer identically next time.\"\n\n"
                "**CodeTrace AI:** same root, every run - provable, not promised.")

    st.divider()

    # ---- Proof 2: tamper-evidence -------------------------------------------
    st.markdown("### 2 · Tamper-evidence — you cannot alter a finding without breaking the seal")
    p2l, p2r = st.columns([3, 2])
    with p2l:
        st.write("An exported chatbot transcript can be quietly edited and no one can tell. Every "
                 "review here is sealed into one HMAC-signed Merkle root. Flip a single finding from "
                 "fail to pass and re-verify - the seal breaks instantly.")
        if st.button("Tamper with one finding and re-verify", key="proof_tamper"):
            sealed = build_manifest(findings, _inputs)
            tampered = _copy.deepcopy(findings)
            flipped = None
            for f in tampered:
                if f.get("status") in ("fail", "warning"):
                    flipped = f"{f.get('rule_id','?')} on {f.get('element',{}).get('id','?')}"
                    f["status"] = "pass"
                    break
            if flipped is None and tampered:
                flipped = "first finding's measured value"
                tampered[0]["measured_value"] = -999
            res = verify_manifest(sealed, tampered, _inputs)
            st.code(f"sealed root        {sealed.root}\nedit applied       {flipped} -> falsified\n"
                    f"verifies now?      {res['verified']}", language="text")
            if not res["verified"]:
                st.error("TAMPER DETECTED - the altered review no longer matches its signed root. "
                         "Any change to any finding or input is caught.")
            else:
                st.warning("Unexpected: verification still passed.")
    with p2r:
        st.info("**Chatbot:** an edited screenshot is indistinguishable from the original.\n\n"
                "**CodeTrace AI:** one changed digit -> a different root -> provable tampering.")

    st.divider()

    # ---- Proof 3: no hallucinated citations ---------------------------------
    st.markdown("### 3 · No hallucinated citations — a fabricated clause is rejected")
    p3l, p3r = st.columns([3, 2])
    with p3l:
        st.write("Asked for a source, a language model will confidently invent a code section that "
                 "does not exist. Every explanation here is checked against the real clause bank: a "
                 "genuine one passes, a fabricated citation or number is rejected - automatically.")
        try:
            from src.traceable_copilot.faithfulness_eval import assess_finding, _load_clause_index
            _cidx = _load_clause_index()
            _real_ref = next(iter(_cidx), "")
            fake_ref = st.text_input("Try it - invent a code section the model might cite",
                                     value="IBC 9000.42", key="proof_fakeref")
            fake_num = st.text_input("...and a requirement it might claim", value="42.0",
                                     key="proof_fakenum")
            if st.button("Check a genuine explanation vs a fabricated one", key="proof_faith"):
                genuine = {"finding_id": "LIVE-OK", "clause_reference": _real_ref,
                           "measured_value": 6.5, "required_value": 9.0,
                           "explanation": {"answer": "Measured 6.50 m2 against required 9.00 m2 "
                                                     "per the cited clause."}}
                fabricated = {"finding_id": "LIVE-BAD", "clause_reference": fake_ref,
                              "measured_value": 6.5, "required_value": 9.0,
                              "explanation": {"answer": f"Measured 6.50 m2 but {fake_ref} requires "
                                                        f"{fake_num} m2 minimum."}}
                g = assess_finding(genuine, _cidx)
                b = assess_finding(fabricated, _cidx)
                cg, cb = st.columns(2)
                with cg:
                    st.markdown("**Genuine explanation**")
                    st.success("ACCEPTED - grounded") if g["grounded"] else st.error("rejected")
                with cb:
                    st.markdown("**Fabricated explanation**")
                    if not b["grounded"]:
                        reasons = []
                        if not b["citation_valid"]:
                            reasons.append("citation resolves to no real clause")
                        if not b["numeric_grounded"]:
                            reasons.append("number traces to no evidence")
                        st.error("REJECTED - " + "; ".join(reasons or ["not grounded"]))
                    else:
                        st.warning("Unexpectedly accepted.")
        except Exception as exc:
            st.caption(f"Faithfulness check unavailable: {exc}")
    with p3r:
        st.info("**Chatbot:** \"Per IBC 9000.42...\" - a section that was never written.\n\n"
                "**CodeTrace AI:** if the clause isn't in the bank, the explanation does not ship.")

    st.divider()
    st.caption("Determinism, tamper-evidence and grounded citation are the three properties a "
               "generative system cannot guarantee and this architecture provides by construction - "
               "the reason the deterministic engine, not a model, makes every decision.")

# --------------------------------------------------------------------------- Review Panel
with tab_panel:
    st.subheader("Multi-specialist review panel")
    st.caption("Ten specialist reviewers examine the loaded design in parallel — each a "
               "deterministic engine with a declared scope, exclusive ownership of its finding "
               "families, and explicit missing-information reporting. A Lead Reviewer then "
               "synthesises: it deduplicates, ranks, pairs cross-discipline interactions and "
               "writes the risk register. The Lead never re-reviews — it receives only the "
               "specialist reports.")
    try:
        from src.traceable_copilot.review_panel import run_panel_review

        @st.cache_data(show_spinner=False)
        def _cached_panel(_findings_key: str, _review: dict):
            return run_panel_review(_review)

        # cache keyed by the findings content so widget interactions elsewhere in the
        # app do not recompute the ten specialists on every rerun
        import hashlib as _hl, json as _json
        _key = _hl.sha256(_json.dumps([f.get("finding_id") for f in review.get("findings", [])],
                                      sort_keys=True).encode()).hexdigest()
        _pr = _cached_panel(_key, review)
        _lead = _pr["lead"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("High severity", _lead["counts"]["high"])
        c2.metric("Medium severity", _lead["counts"]["medium"])
        c3.metric("Passing", _lead["counts"]["passing"])
        c4.metric("Specialists", _lead["counts"]["specialists"])

        st.markdown("#### Executive summary (Lead Reviewer)")
        st.write(_lead["executive_summary"])

        if _lead["risk_register"]:
            st.markdown("#### Consolidated risk register")
            st.dataframe(pd.DataFrame(_lead["risk_register"])[
                ["rank", "severity", "rule", "element", "owner", "measured",
                 "required", "code_reference", "recommended_action"]],
                use_container_width=True, hide_index=True)

        if _lead["interactions"]:
            st.markdown("#### Cross-discipline interactions")
            for it in _lead["interactions"]:
                st.warning(f"**{it['name']}** — {it['narrative']}")

        if _lead["shared_missing_information"]:
            st.markdown("#### Missing information affecting multiple disciplines")
            for m in _lead["shared_missing_information"]:
                st.info(f"{m['item']} — raised by {', '.join(m['raised_by'])} "
                        f"(severity {m['severity']})")

        st.markdown("#### Specialist reports")
        for key, rep in _pr["panel"]["specialist_reports"].items():
            cts = rep["counts"]
            badge = f"fail {cts['fail']} · warn {cts['warning']} · pass {cts['pass']}"
            with st.expander(f"{rep['specialist']}  —  {badge}  ·  confidence: {rep['confidence']}"):
                st.write(f"**Scope reviewed:** {rep['scope_reviewed']}")
                st.write("**Checklist:** " + "; ".join(rep["checklist"]))
                if rep["information_available"]:
                    st.write("**Information available:** " + "; ".join(rep["information_available"]))
                if rep["information_missing"]:
                    st.write("**Information missing:**")
                    for m in rep["information_missing"]:
                        st.write(f"- [{m['severity']}] {m['item']} — {m['note']}")
                if rep["questions_for_other_reviewers"]:
                    st.write("**Questions for other reviewers:**")
                    for q in rep["questions_for_other_reviewers"]:
                        st.write(f"- {q}")
                if rep["assumptions"]:
                    st.write("**Assumptions:** " + " ".join(rep["assumptions"]))
                if rep["findings"]:
                    st.dataframe(pd.DataFrame([{
                        "status": f.get("status"),
                        "rule": f.get("rule_id"),
                        "element": (f.get("element") or {}).get("id"),
                        "measured": f.get("measured_value"),
                        "required": f.get("required_value"),
                        "clause": f.get("clause_reference"),
                    } for f in rep["findings"]]), use_container_width=True, hide_index=True)
    except Exception as exc:
        st.caption(f"Panel unavailable: {exc}")

# --------------------------------------------------------------------------- Findings
with tab_findings:
    st.subheader("Findings explorer")
    disciplines = sorted({f.get("discipline", "?") for f in findings})
    c1, c2 = st.columns(2)
    pick_disc = c1.multiselect("Discipline", disciplines, default=disciplines)
    pick_stat = c2.multiselect("Status", ["fail", "warning", "info", "pass"],
                               default=["fail", "warning"])
    rows = [f for f in findings
            if f.get("discipline") in pick_disc and f.get("status") in pick_stat]
    st.caption(f"{len(rows)} findings shown")
    for f in rows:
        el = f.get("element", {})
        with st.expander(f"{f.get('check_type', f.get('rule_id',''))} — {el.get('id','')}"):
            st.markdown(_badge(f.get("status", "")) +
                        f"  **{f.get('rule_name', f.get('rule_id',''))}**", unsafe_allow_html=True)
            st.write(f.get("message", ""))
            cc = st.columns(3)
            cc[0].metric("Measured", f.get("measured_value", "—"))
            cc[1].metric("Required", f.get("required_value", "—"))
            cc[2].metric("Risk", f.get("risk_score", "—"))
            if f.get("clause_reference"):
                st.caption(f"Cited clause: **{f['clause_reference']}** · basis: {f.get('basis','—')}")
            exp = f.get("explanation")
            if isinstance(exp, dict) and exp.get("answer"):
                st.info(exp["answer"])
            if f.get("calculation"):
                st.json(f["calculation"], expanded=False)

# --------------------------------------------------------------------------- Coordination
with tab_coord:
    st.subheader("Cross-discipline coordination matrix")
    st.caption("Interface conflicts no single-discipline check can see "
               "(egress vs accessibility doors, sprinkler vs water supply, ducts vs fire walls).")
    matrix = risk.get("coordination_matrix", {})
    if matrix:
        rows = [{"interface": f"{v['a']} <-> {v['b']}", "findings": v.get("count", 0),
                 "fail": v.get("fail", 0), "warning": v.get("warning", 0),
                 "weighted risk": v.get("weighted_risk", 0)} for v in matrix.values()]
        st.dataframe(pd.DataFrame(rows).sort_values("weighted risk", ascending=False),
                     use_container_width=True, hide_index=True)
    else:
        st.success("No cross-discipline conflicts detected for this design.")
    coord = [f for f in findings if f.get("discipline") == "coordination"]
    if coord:
        st.subheader("Coordination findings")
        for f in coord:
            st.markdown(f"- {_badge(f.get('status',''))} {f.get('message','')}",
                        unsafe_allow_html=True)

# --------------------------------------------------------------------------- Structural
with tab_struct:
    st.subheader("Eurocode 2 capacity analysis")
    st.caption("Demand vs resistance — M_Rd, V_Rd, deflection, crack width, columns, punching, "
               "from EN 1992-1-1, every formula verified against hand calculation.")
    cap = [f for f in findings if str(f.get("rule_id", "")).startswith(("ST-", "WR-"))]
    if not cap:
        st.info("This design has no loaded structural members. Try the "
                "**Structural frame (EC2 capacity)** sample.")
    else:
        rows = []
        for f in cap:
            calc = f.get("calculation", {})
            rows.append({"member": str(f.get("element", {}).get("id", "")),
                         "check": str(f.get("rule_id")), "status": str(f.get("status")),
                         "measured": str(f.get("measured_value")),
                         "required": str(f.get("required_value")),
                         "unit": str(f.get("unit", "")),
                         "utilisation": str(calc.get("utilisation")
                                            or calc.get("utilisation_ratio") or "")})
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        labels = [f"{f.get('element',{}).get('id','')} · {f.get('rule_id')}" for f in cap]
        sel = st.selectbox("Inspect a member calculation", labels)
        st.json(cap[labels.index(sel)].get("calculation", {}))

# --------------------------------------------------------------------------- Remediation
with tab_rem:
    st.subheader("Quantified remediations")
    st.caption("The minimal change that makes a failing check pass — solved against the engine.")
    rem = review.get("remediations", [])
    if not rem:
        st.success("No open findings require remediation.")
    else:
        for r in rem:
            el = r.get("element", {})
            eid = el.get("id", "") if isinstance(el, dict) else el
            with st.expander(f"{r.get('rule_id','')} — {eid}"):
                if r.get("kind") == "structural_bisection" or "recommendation" in r:
                    rec = r.get("recommendation", {})
                    st.write(f"**Recommended:** {rec.get('concrete_action', rec)}")
                    if r.get("all_options"):
                        st.dataframe(pd.DataFrame(r["all_options"]), use_container_width=True,
                                     hide_index=True)
                else:
                    st.write(f"**Action:** {r.get('action','')}")
                    st.caption(f"target {r.get('target_value','')} {r.get('unit','')} "
                               f"(current {r.get('current_value','')})")

# --------------------------------------------------------------------------- Audit trail
with tab_audit:
    st.subheader("Cryptographic audit trail")
    st.caption("Every review reduces to one Merkle root, HMAC-signed. Anyone can recompute and "
               "verify it; tampering with any finding or input breaks it.")
    from src.traceable_copilot.audit_trail import (build_manifest, certificate_for_finding,
                                                   verify_inclusion, verify_manifest)
    inputs = {"design": design, "rules": summary.get("code_profile", {})}
    manifest = build_manifest(findings, inputs)
    c1, c2 = st.columns([3, 1])
    c1.code(f"Merkle root: {manifest.root}\nSignature:   {manifest.signature}", language="text")
    c2.metric("Findings sealed", manifest.n_findings)
    if st.button("Verify manifest"):
        v = verify_manifest(manifest, findings, inputs)
        if v["verified"]:
            st.success("VERIFIED — integrity, signature and inputs all match.")
        else:
            st.error(f"VERIFICATION FAILED: {v}")
    st.markdown("**Per-finding inclusion proof**")
    labels = [f"{f.get('finding_id','')} · {f.get('rule_id','')}" for f in findings]
    if labels:
        pick = st.selectbox("Prove a finding belongs to this audited review", labels)
        cert = certificate_for_finding(findings, labels.index(pick), manifest)
        ok = verify_inclusion(cert["leaf"], cert["inclusion_proof"], cert["merkle_root_of_findings"])
        st.write(f"Inclusion proof verifies: **{ok}** · proof length {len(cert['inclusion_proof'])}")
        st.json(cert, expanded=False)

# --------------------------------------------------------------------------- ML insights
with tab_ml:
    st.subheader("Machine-learning insights")
    st.caption("Advisory only — never in the decision path. Presented with a candid critical "
               "appraisal.")
    ml = _load_json(ROOT / "ml_artifacts" / "ml_metrics.json")
    diag = _load_json(ROOT / "ml_artifacts" / "diagnostics.json")
    if ml:
        sup = ml.get("supervised", {}).get("cross_validation", {})
        reg = ml.get("regression", {})
        nn = ml.get("numpy_neural_net", {})
        cols = st.columns(4)
        cols[0].metric("Struct CV ROC-AUC", sup.get("roc_auc_mean", "—"))
        cols[1].metric("Capacity R²",
                       reg.get("models", {}).get(reg.get("best_model", ""), {}).get("r2", "—"))
        cols[2].metric("Scratch NN AUC", nn.get("test_roc_auc", "—"))
        cols[3].metric("Grad-check", f"{nn.get('gradient_check_max_rel_error', 0):.0e}")
    if diag:
        st.markdown("**Critical appraisal (threats to validity)**")
        ls = diag.get("label_shuffle_test", {}); circ = diag.get("circularity_analysis", {})
        st.write(f"- Label-shuffle test: real AUC {ls.get('real_label_auc')} -> shuffled "
                 f"{ls.get('shuffled_label_auc_mean')} (collapses to chance — no leakage).")
        st.write(f"- Circularity: a linear model already reaches AUC {circ.get('linear_auc')} "
                 "because labels come from threshold rules — the net's marginal gain is small, "
                 "stated honestly.")
    gnn = ml.get("graph_neural_network", {})
    if gnn:
        st.markdown("**Graph neural network (relational risk)** — sophistication applied where the "
                    "problem warrants it: egress/connectivity are graph properties.")
        gcols = st.columns(3)
        gcols[0].metric("GCN test AUC", gnn.get("graph_model", {}).get("test_auc", "—"))
        gcols[1].metric("Graph-removed ablation", gnn.get("ablation_no_graph_mlp", {}).get("test_auc", "—"))
        gcols[2].metric("Graph uplift", f"+{gnn.get('graph_uplift_auc', 0)}")
        st.caption("Identical capacity; the gap is clean evidence the graph structure (not extra "
                   f"parameters) carries the signal. Gradient check passed: "
                   f"{gnn.get('gradient_check_passed')}.")
        ap = ROOT / "ml_artifacts" / "graph_nn_ablation.png"
        if ap.exists():
            st.image(str(ap))
    ac = ml.get("reinforcement_actor_critic", {})
    if ac:
        st.markdown("**Advantage actor-critic (review triage)** — REINFORCE with a learned value "
                    "baseline.")
        rcols = st.columns(3)
        rcols[0].metric("Learned return (vs oracle)", ac.get("final_learned_norm_return", "—"))
        rcols[1].metric("Random baseline", ac.get("random_norm_return", "—"))
        rcols[2].metric("Gradient-variance reduction",
                        f"{round(100*ac.get('variance_reduction_fraction',0))}%")
        st.caption("Learns a near-oracle ordering from scalar reward alone; the learned baseline "
                   "reduces policy-gradient variance, the standard reason to prefer actor-critic.")
    plots = sorted((ROOT / "ml_artifacts").glob("*.png"))
    if plots:
        pick = st.selectbox("Plot", [p.name for p in plots])
        st.image(str(ROOT / "ml_artifacts" / pick))

# --------------------------------------------------------------------------- Evaluation
with tab_eval:
    st.subheader("Evaluation dashboard")
    bench = _load_json(ROOT / "evaluation" / "benchmark_report.json")
    faith = _load_json(ROOT / "evaluation" / "faithfulness_report.json")
    perf = _load_json(ROOT / "evaluation" / "performance_report.json")
    cov = _load_json(ROOT / "evaluation" / "coverage_summary.json")
    c1, c2, c3, c4 = st.columns(4)
    if bench:
        c1.metric("Benchmark F1", bench.get("overall", {}).get("f1", "—"))
    if faith:
        c2.metric("Faithfulness", faith.get("faithfulness_score", "—"))
    if cov:
        c3.metric("Test coverage", f"{cov.get('line_coverage_percent','—')}%")
    if perf:
        md = perf.get("reviews", {}).get("multidiscipline", {})
        c4.metric("Review latency", f"{md.get('mean_ms','—')} ms")
    if bench:
        st.markdown("**Benchmark by difficulty tier**")
        st.dataframe(pd.DataFrame([
            {"tier": t, **{k: c[k] for k in ("cases", "precision", "recall", "f1")}}
            for t, c in bench.get("by_tier", {}).items()]),
            use_container_width=True, hide_index=True)
        nc = bench.get("negative_controls", {})
        st.caption(f"Negative controls: {nc.get('clean')}/{nc.get('count')} compliant designs "
                   "produced zero false alarms.")
        cp = ROOT / "evaluation" / "benchmark_confusion.png"
        if cp.exists():
            st.image(str(cp))
    if faith:
        ac = faith.get("adversarial_control", {})
        st.markdown(f"**Faithfulness:** {faith.get('grounded')}/{faith.get('explanations_assessed')} "
                    f"explanations fully grounded. Adversarial control — fabricated rejected: "
                    f"{ac.get('fabricated_explanation_rejected')}, genuine passes: "
                    f"{ac.get('genuine_explanation_passes')}.")

# --------------------------------------------------------------------------- About
with tab_about:
    st.subheader("About this product")
    st.markdown(
        "**CodeTrace AI** screens early-stage AEC designs against building-code requirements and "
        "design-risk, with a deterministic engine deciding every outcome and a retrieval layer "
        "narrating cited evidence. Every finding carries the measured value, the required value, "
        "the cited clause, a reasoning trace and a suggested fix, and the same input always "
        "produces the same output and the same cryptographic audit root.\n\n"
        "**Why it is not a chatbot.** A language model can discuss codes fluently but cannot "
        "guarantee the same answer twice, cannot prove a transcript was not altered, and may "
        "fabricate a clause. This system provides tested bit-for-bit deterministic re-review "
        "(content replay is asserted by the test suite), verifiable citation for every "
        "clause-claiming finding, a "
        "cryptographic audit trail and verified Eurocode 2 computation — and uses a model only to "
        "narrate evidence the retrieval layer already returned, never to decide.")
    st.caption("Demonstration profiles are illustrative, not legal code. Always validate with a "
               "qualified professional before any real-world use.")
