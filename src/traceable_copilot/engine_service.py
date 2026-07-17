"""Headless review service.

A single high-level entry point, :func:`review_drawing`, that the desktop GUI
and command line both call. It chains the existing components — drawing
ingestion, validation, the deterministic rule engine, clause retrieval,
remediation, and retrieval-grounded explanation — and optionally writes the
full report bundle. Keeping this logic out of the GUI means it is unit-testable
without a display.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .assumptions import infer_assumptions
from .drawing_ingest import ingest_drawing, supported_extensions
from .engineering_checks import run_engineering_checks
from .structural_capacity_checks import run_capacity_checks
from .multidiscipline_checks import run_multidiscipline_checks
from .coordination_checks import run_coordination_checks
from .profiles import apply_profile, load_profile
from .llm_explainer import LlmConfig, select_explainer
from .loader import load_json, save_json
from .provenance import build_review_manifest
from .rag_corpus import build_rag_corpus
from .rag_index import build_hybrid_index
from .remediation import enrich_with_remediation
from .report import build_markdown_report, write_html_report, write_markdown_report
from .resources import resource_path
from .retrieval import ClauseRetriever
from .rule_engine import run_checks, summarize_findings
from .validation import validate_design_case, validate_rulepack

DEFAULT_RULES = "data/rules.json"
DEFAULT_CLAUSES = "data/clause_bank.json"
DEFAULT_OCCUPANCY = "data/occupancy_profiles.json"
DEFAULT_STRUCT_RULES = "data/struct_rules.json"
DEFAULT_STRUCT_CLAUSES = "data/struct_clause_bank.json"
DEFAULT_DISCIPLINE_RULES = "data/discipline_rules.json"
DEFAULT_DISCIPLINE_CLAUSES = "data/discipline_clause_bank.json"

_STRUCT_OWNER = {
    "structural": "Structural Engineering",
    "water_retaining": "Structural (water-retaining design)",
}

_DISCIPLINE_OWNER = {
    "fire": "Fire / Life-Safety Engineering",
    "mep": "MEP Engineering",
    "plumbing": "Public Health / Plumbing Engineering",
    "accessibility": "Accessibility / Inclusive Design",
    "environmental": "Sustainability / Building Physics",
}


def _normalize_struct_for_corpus(struct_rules: dict[str, Any],
                                 struct_clauses: dict[str, Any]) -> tuple[list, list]:
    """Map the structural rulepack/clause-bank into the field names the RAG corpus
    builder expects (clause_reference / rule_id / name / text)."""
    rules = []
    for r in struct_rules.get("rules", []):
        rules.append({
            "rule_id": r.get("id"),
            "name": r.get("name"),
            "check_type": r.get("id"),
            "clause_reference": r.get("clause_reference"),
            "rationale": f"{r.get('discipline','structural')} check, basis: {r.get('basis','code')}.",
            "suggested_actions": [],
        })
    clauses = []
    for c in struct_clauses.get("clauses", []):
        clauses.append({
            "clause_reference": c.get("reference"),
            "title": c.get("title"),
            "text": c.get("text"),
            "source_note": c.get("code_family"),
        })
    return rules, clauses


def _resolve(path: str | None) -> str | None:
    if path is None:
        return None
    return resource_path(path)


def review_drawing(
    drawing_path: str,
    *,
    design_basis: dict | None = None,
    selected_disciplines: list[str] | None = None,
    assumption_overrides: dict | None = None,
    geotech_data: dict | None = None,
    transport_data: dict | None = None,
    extraction_confirmations: dict | None = None,
    review_decisions: dict | None = None,
    scale_confirmation: dict | None = None,
    code_pack: dict | None = None,
    rules_path: str = DEFAULT_RULES,
    clauses_path: str = DEFAULT_CLAUSES,
    occupancy_profile_path: str | None = DEFAULT_OCCUPANCY,
    scale_m_per_unit: float | None = None,
    page_number: int = 1,
    explainer_backend: str = "deterministic",
    out_dir: str | None = None,
    explain_limit: int | None = None,
    use_vision: bool = True,
    struct_rules_path: str = DEFAULT_STRUCT_RULES,
    struct_clauses_path: str = DEFAULT_STRUCT_CLAUSES,
    discipline_rules_path: str = DEFAULT_DISCIPLINE_RULES,
    discipline_clauses_path: str = DEFAULT_DISCIPLINE_CLAUSES,
    code_profile: str | None = None,
) -> dict[str, Any]:
    """Review an uploaded drawing and return a structured, traceable result.

    Parameters mirror the GUI controls. ``explainer_backend`` is
    'deterministic' | 'llm' | 'auto'; 'llm'/'auto' use ANTHROPIC_API_KEY when
    present and otherwise fall back to the deterministic explainer.
    ``use_vision`` enables the multimodal backend for images/scanned PDFs.
    When the design carries a structural ``members`` section, the engineering
    detailing checks (structural + water-retaining) run alongside the
    architectural checks.
    """
    rules = load_json(_resolve(rules_path))
    clauses = load_json(_resolve(clauses_path))
    occupancy = load_json(_resolve(occupancy_profile_path)) if occupancy_profile_path else None

    # Structural rulepack (optional; graceful if absent).
    struct_rules: dict[str, Any] = {}
    struct_clauses: dict[str, Any] = {}
    try:
        struct_rules = load_json(_resolve(struct_rules_path)) or {}
        struct_clauses = load_json(_resolve(struct_clauses_path)) or {}
    except Exception:
        struct_rules, struct_clauses = {}, {}

    # Multi-discipline rulepack (fire/MEP/plumbing/accessibility/environmental; optional).
    discipline_rules: dict[str, Any] = {}
    discipline_clauses: dict[str, Any] = {}
    try:
        discipline_rules = load_json(_resolve(discipline_rules_path)) or {}
        discipline_clauses = load_json(_resolve(discipline_clauses_path)) or {}
    except Exception:
        discipline_rules, discipline_clauses = {}, {}

    # Apply the selected jurisdiction code profile (threshold overlay) if any.
    active_profile = load_profile(code_profile)
    if active_profile:
        discipline_rules = apply_profile(discipline_rules, "discipline_rules", active_profile)
        struct_rules = apply_profile(struct_rules, "struct_rules", active_profile)

    design = ingest_drawing(
        drawing_path, scale_m_per_unit=scale_m_per_unit, page_number=page_number, use_vision=use_vision
    )

    # Externally supplied basis data (app pages / JSON) merges BEFORE anything
    # reads the model, so screenings and the extraction ledger both see it.
    for _extra in (geotech_data, transport_data):
        for _k, _v in (_extra or {}).items():
            if _v not in (None, "", [], {}):
                design[_k] = _v

    # Drawing intelligence: scale state on every design (structured inputs are
    # confirmed by nature; drawing inputs need a supplied or confirmed scale),
    # plus vector/raster classification and symbol candidates for PDFs.
    from src.traceable_copilot.drawing_intelligence import (
        analyze_pdf, apply_scale_gate, scale_state_for_design)
    _detected_scale = None
    if str(drawing_path).lower().endswith(".pdf"):
        try:
            _di = analyze_pdf(drawing_path)
            design["_drawing_intelligence"] = _di
            _detected_scale = _di.get("scale_candidates") or None
        except Exception as _di_err:   # intelligence is additive, never fatal
            design["_drawing_intelligence"] = {"error": str(_di_err)}
    if scale_confirmation and scale_confirmation.get("statement"):
        # the reviewer's confirmation overrides whatever the source declared
        design["scale_state"] = scale_state_for_design(
            design, scale_m_per_unit, manual_confirmation=scale_confirmation)
    else:
        design["scale_state"] = design.get("scale_state") or scale_state_for_design(
            design, scale_m_per_unit, detected=_detected_scale,
            manual_confirmation=None)

    # Extraction confidence — phase 1 (pre-engine): build the per-object ledger
    # and apply human confirmations. `modified` values patch the model HERE, so
    # every rule genuinely re-runs on the human's corrected value; `rejected`
    # and confidence effects are applied to findings in phase 2, post-review.
    from src.traceable_copilot.extraction_confidence import (
        apply_confirmations, build_extraction_ledger, extraction_rollup,
        link_and_downgrade)
    _ledger = build_extraction_ledger(design, source_file=str(drawing_path))
    apply_confirmations(design, _ledger, extraction_confirmations)
    design["_extraction_ledger"] = _ledger

    retriever = ClauseRetriever(clauses)
    has_rooms = bool(design.get("rooms"))
    has_members = bool(design.get("members"))
    run_architectural = has_rooms or not has_members

    enriched: list[dict[str, Any]] = []
    if run_architectural:
        raw = run_checks(design, rules, occupancy_profile=occupancy)
        enriched = enrich_with_remediation([retriever.attach_clause(f) for f in raw])

    # Engineering detailing checks (structural + water-retaining), if a structural model exists.
    struct_corpus_rules, struct_corpus_clauses = [], []
    if has_members and struct_rules.get("rules"):
        struct_findings = run_engineering_checks(design, struct_rules, struct_clauses)
        struct_findings = enrich_with_remediation(struct_findings)
        for sf in struct_findings:
            owner = _STRUCT_OWNER.get(sf.get("discipline", ""))
            if owner:
                sf.setdefault("remediation", {})["owner_discipline"] = owner
        enriched = enriched + struct_findings
        struct_corpus_rules, struct_corpus_clauses = _normalize_struct_for_corpus(struct_rules, struct_clauses)

    # EC2 capacity analysis (demand vs resistance) for members carrying design actions.
    capacity_findings = run_capacity_checks(design)
    if capacity_findings:
        capacity_findings = enrich_with_remediation(capacity_findings)
        for cf in capacity_findings:
            cf.setdefault("remediation", {})["owner_discipline"] = "Structural Engineering"
        enriched = enriched + capacity_findings

    # Steel member and connection checks (EN 1993) when a steel schedule is present.
    if design.get("steel_members") or design.get("connections"):
        from .steel_analysis import run_steel_checks
        stl_findings = enrich_with_remediation(run_steel_checks(design))
        for sf in stl_findings:
            sf.setdefault("remediation", {})["owner_discipline"] = "Structural Steel Engineering"
        enriched = enriched + stl_findings

    # Geotechnical checks (bearing / sliding / settlement) for shallow foundations.
    if design.get("foundations"):
        from .geotech_analysis import run_geotech_checks
        geo_findings = enrich_with_remediation(run_geotech_checks(design))
        for gf in geo_findings:
            gf.setdefault("remediation", {})["owner_discipline"] = "Geotechnical Engineering"
        enriched = enriched + geo_findings

    # Multi-discipline checks (fire/MEP/plumbing/accessibility/environmental), when rooms or
    # building systems are present. Applicability-gated per check, so sparse models are safe.
    disc_corpus_rules, disc_corpus_clauses = [], []
    has_systems = bool(design.get("systems") or design.get("project", {}).get("systems"))
    if (has_rooms or has_systems) and discipline_rules.get("rules"):
        disc_findings = run_multidiscipline_checks(design, discipline_rules, discipline_clauses)
        disc_findings = enrich_with_remediation(disc_findings)
        for df in disc_findings:
            owner = _DISCIPLINE_OWNER.get(df.get("discipline", ""))
            if owner:
                df.setdefault("remediation", {})["owner_discipline"] = owner
        enriched = enriched + disc_findings
        disc_corpus_rules, disc_corpus_clauses = _normalize_struct_for_corpus(
            discipline_rules, discipline_clauses)

    # Cross-discipline coordination: reason over the combined findings for interface conflicts.
    coordination = run_coordination_checks(design, enriched)
    if coordination:
        coordination = enrich_with_remediation(coordination)
        for cf in coordination:
            cf.setdefault("remediation", {})["owner_discipline"] = "Design Coordination / BIM"
        enriched = enriched + coordination

    # Retrieval-grounded explanations over the combined (architectural + structural + discipline) corpus.
    corpus = build_rag_corpus(rules + struct_corpus_rules + disc_corpus_rules,
                              clauses + struct_corpus_clauses + disc_corpus_clauses)
    index = build_hybrid_index(corpus)
    explainer = select_explainer(index, backend=explainer_backend, config=LlmConfig())
    for finding in (enriched if explain_limit is None else enriched[:explain_limit]):
        explanation = explainer.explain(finding)
        explanation.setdefault("generation_backend", "deterministic_template")
        finding["explanation"] = explanation

    # IDS-like information requirements: missing required properties become
    # missing-information findings (requirement semantics in the IDS spirit;
    # not buildingSMART IDS XML conformance — the findings say so).
    from src.traceable_copilot.interop import validate_information_requirements
    enriched = enriched + validate_information_requirements(design)

    # Code Pack Factory: the active pack is recorded in EVERY review — the
    # built-in demonstration banks are themselves a pack with a demo license
    # and a computed source hash. Only ACTIVE (approved + tested) pack rules
    # ever execute; drafts are structurally excluded.
    from src.traceable_copilot.code_pack_factory import (
        builtin_demo_pack_descriptor, pack_label, run_pack_rules)
    import os as _os
    _pack = code_pack or builtin_demo_pack_descriptor(
        _os.path.dirname(_os.path.dirname(_os.path.dirname(
            _os.path.abspath(__file__)))))
    design["_code_pack"] = {k: _pack.get(k) for k in
                            ("pack_id", "authority", "code_family",
                             "edition_year", "license_status",
                             "approval_state", "source_document_hash")}
    design["_code_pack"]["label"] = pack_label(_pack) if _pack.get(
        "jurisdiction") or _pack.get("pack_id") else ""
    if code_pack:
        enriched = enriched + run_pack_rules(design, code_pack)

    # Transportation and site access screening (TRA-*): conceptual coverage of
    # access, circulation, parking, pedestrian, fire and construction access —
    # no traffic engineering.
    from src.traceable_copilot.transportation_site_access import screen_transportation
    _ts_findings, _ts_summary = screen_transportation(design, design_basis)
    enriched = enriched + _ts_findings
    design["_transport_screening"] = _ts_summary

    # Geotechnical report completeness and risk screening (GEO-* screening IDs):
    # completeness of the declared basis, never geotechnical design.
    from src.traceable_copilot.geotech_screening import screen_geotech_basis
    _gs_findings, _gs_summary = screen_geotech_basis(design, design_basis)
    enriched = enriched + _gs_findings
    design["_geotech_screening"] = _gs_summary

    # Global structural system screening: conceptual coherence of the declared
    # system (STR-GLOBAL-*), deterministic and bounded — no global analysis.
    from src.traceable_copilot.structural_global import screen_global_structure
    _sg_findings, _sg_summary = screen_global_structure(design, design_basis)
    enriched = enriched + _sg_findings
    design["_global_screening"] = _sg_summary

    # Engineering scope matrix: the coverage declaration, generated from the
    # design's entities, the declared basis, the selected disciplines and the
    # implemented rule packs — an input-side fact, not a post-hoc summary.
    from src.traceable_copilot.scope_matrix import build_scope_matrix
    _scope = build_scope_matrix(design, design_basis, selected_disciplines)
    design["_scope_matrix"] = _scope

    # Design basis of review: record the declared basis, emit DB-MISSING-*
    # findings for undeclared required items (status info — a limit on validity,
    # not a code violation), and publish readiness + hash for audit and UI.
    from src.traceable_copilot.design_basis import (
        basis_findings, basis_hash, validate_basis)
    _basis = design_basis if design_basis is not None else design.get("design_basis")
    design["design_basis"] = _basis or {}
    _bv = validate_basis(_basis, design)
    enriched = enriched + basis_findings(_basis, design)

    # Contract hardening: normalise both finding-schema generations to the
    # per-finding contract (severity, confidence, inputs, assumptions,
    # recommended action, human-reviewer flag) — deterministic, fill-only.
    from src.traceable_copilot.finding_contract import harden_finding
    _ing_conf = str((design.get("ingestion") or {}).get("confidence") or "medium")
    enriched = [harden_finding(f, _ing_conf) for f in enriched]

    # Engineering assumption register: unify all assumption sources, apply human
    # review overrides, link entries to findings and let weak/contested
    # assumptions pull finding confidence down (never up, never status).
    from src.traceable_copilot.assumption_register import (
        apply_overrides, build_assumption_register,
        downgrade_confidence_for_unconfirmed_assumptions, register_rollup)
    _register = build_assumption_register(design, enriched, _basis)
    design["_assumption_register"] = _register
    apply_overrides(_register, assumption_overrides)
    enriched = [downgrade_confidence_for_unconfirmed_assumptions(f, _register)
                for f in enriched]

    # Extraction confidence — phase 2 (post-review): link findings to the
    # objects they ride on, label extraction reliability, downgrade on weak
    # unconfirmed sources, invalidate on rejection. Status is never touched.
    link_and_downgrade(enriched, _ledger)

    # Human reviewer workflow: annotate every finding with its lifecycle state
    # (open by default — no finding is final until a human accepts or resolves
    # it) and validate requires-information links against real gaps.
    from src.traceable_copilot.reviewer_workflow import (
        apply_review_decisions, workflow_rollup)
    _wf_problems = apply_review_decisions(enriched, review_decisions)

    # Scale gate: dimensional findings are computed but not FINAL until the
    # scale is confirmed (structured and reviewer-supplied scales are).
    _scale_finding = apply_scale_gate(enriched, design)
    if _scale_finding is not None:
        enriched.append(_scale_finding)

    summary = summarize_findings(enriched)
    summary["code_pack"] = design.get("_code_pack")
    summary["scale_state"] = design.get("scale_state")
    summary["review_workflow"] = workflow_rollup(enriched)
    if _wf_problems:
        summary["review_workflow"]["validation_problems"] = _wf_problems
    summary["extraction"] = extraction_rollup(_ledger, enriched)
    summary["transport_screening"] = {k: _ts_summary.get(k) for k in
                                      ("applicable", "counts", "limitation")}
    summary["geotech_screening"] = {k: _gs_summary.get(k) for k in
                                    ("applicable", "completeness_score",
                                     "counts", "limitation")}
    summary["global_screening"] = {k: _sg_summary.get(k) for k in
                                   ("applicable", "counts", "limitation")}
    summary["assumption_register"] = register_rollup(_register)
    summary["scope"] = {"counts": _scope["counts"],
                        "selected_but_not_reviewable": _scope["selected_but_not_reviewable"]}
    summary["design_basis"] = {
        "readiness_score": _bv["readiness_score"],
        "completeness": _bv["completeness"],
        "missing_critical": _bv["missing_critical"],
        "basis_declared": _bv["basis_declared"],
        "basis_sha256": basis_hash(_basis),
    }
    # Discipline / basis coverage rollup.
    discipline_rollup: dict[str, dict[str, int]] = {}
    for f in enriched:
        disc = f.get("discipline", "architectural")
        bucket = discipline_rollup.setdefault(disc, {"fail": 0, "warning": 0, "info": 0, "pass": 0,
                                                      "code": 0, "good_practice": 0, "total": 0})
        st = f.get("status", "info")
        if st in bucket:
            bucket[st] += 1
        basis = f.get("basis")
        if basis in ("code", "good_practice"):
            bucket[basis] += 1
        bucket["total"] += 1
    summary["disciplines"] = discipline_rollup
    summary["code_profile"] = {
        "profile_id": (active_profile or {}).get("profile_id", "generic_demo"),
        "jurisdiction": (active_profile or {}).get("jurisdiction", "Generic baseline (demonstration)"),
    }
    assumptions = infer_assumptions(design)
    manifest = build_review_manifest(design=design, rules=rules, clauses=clauses, findings=enriched)

    # Cryptographic audit trail (Merkle root + HMAC signature over findings & inputs).
    try:
        from .audit_trail import build_manifest as _build_audit
        audit = _build_audit(enriched, inputs={"design": design, "rules": rules})
        audit_manifest = {"root": audit.root, "signature": audit.signature,
                          "timestamp": audit.timestamp, "engine_version": audit.engine_version,
                          "n_findings": audit.n_findings, "input_hashes": audit.input_hashes}
    except Exception:
        audit_manifest = {}

    # Quantified remediations (minimal change to make each open finding pass).
    try:
        from .remediation_solver import remediate_review
        remediations = remediate_review(enriched, design)
    except Exception:
        remediations = []

    result = {
        "scope_matrix": _scope,
        "assumption_register": _register,
        "project": design.get("project", {}),
        "ingestion": design.get("ingestion", {}),
        "summary": summary,
        "assumptions": assumptions,
        "validation": {
            "design": validate_design_case(design),
            "rulepack": validate_rulepack(rules, clauses),
        },
        "review_manifest": manifest,
        "audit_trail": audit_manifest,
        "remediations": remediations,
        "design": design,
        "findings": enriched,
        "reports": {},
    }

    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        stem = Path(drawing_path).stem + "_review"
        md_text = build_markdown_report(
            design, enriched, assumptions=assumptions, summary=summary, review_manifest=manifest
        )
        md_path = write_markdown_report(md_text, str(out / f"{stem}.md"))
        html_path = md_path.with_suffix(".html")
        write_html_report(md_text, str(html_path))
        json_path = md_path.with_suffix(".json")
        save_json(result, str(json_path))
        reports = {"markdown": str(md_path), "html": str(html_path), "json": str(json_path)}

        # Annotated plan view + per-review findings PDF (best-effort; never blocks the review).
        try:
            from .plan_render import render_plan

            plan_png = str(out / f"{stem}_plan.png")
            render_plan(design, enriched, plan_png)
            reports["plan_png"] = plan_png
        except Exception:
            plan_png = None
        try:
            from .report_pdf import build_findings_pdf

            pdf_path = str(out / f"{stem}.pdf")
            build_findings_pdf(result, pdf_path, plan_png=plan_png)
            reports["pdf"] = pdf_path
        except Exception:
            pass

        result["reports"] = reports

    return result


def format_supported_filetypes() -> str:
    return ", ".join(supported_extensions())
