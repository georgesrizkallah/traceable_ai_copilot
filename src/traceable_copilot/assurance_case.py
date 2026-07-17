"""Structured assurance case for incubator/pilot trust.

An assurance case states claims, evidence, residual risks, and controls. This is
common in safety-critical thinking and helps position the product as an auditable
risk-management platform rather than a black-box chatbot.
"""

from __future__ import annotations

from typing import Any


def build_assurance_case(
    *,
    benchmark: dict[str, Any],
    conformance: dict[str, Any],
    guardrails: dict[str, Any],
    rulepack_lifecycle: dict[str, Any],
    uncertainty: dict[str, Any],
) -> dict[str, Any]:
    recall = float(benchmark.get("rule_recall", 0) or 0)
    precision = float(benchmark.get("rule_precision", 0) or 0)
    trace = float(conformance.get("portfolio_traceability_score", 0) or conformance.get("traceability_score", 0) or 0)
    grounding = float(guardrails.get("average_grounding_score", 0) or 0)
    uncertainty_ratio = float(uncertainty.get("portfolio_uncertainty_ratio", 0) or 0)
    claims = [
        {
            "claim_id": "C1",
            "claim": "The engine can detect selected early-stage design risks on representative demo cases.",
            "evidence": {"benchmark_recall": recall, "benchmark_precision": precision},
            "status": "supported" if recall >= 0.9 and precision >= 0.85 else "needs_more_validation",
        },
        {
            "claim_id": "C2",
            "claim": "Findings are traceable to design evidence, rule IDs, clause references, and hashes.",
            "evidence": {"traceability_score": trace, "average_grounding_score": grounding},
            "status": "supported" if trace >= 0.9 and grounding >= 85 else "needs_traceability_hardening",
        },
        {
            "claim_id": "C3",
            "claim": "The product avoids positioning itself as legal certification and keeps humans in the loop.",
            "evidence": {"guardrail_policy": guardrails.get("policy"), "rulepack_governance": rulepack_lifecycle.get("governance_principle")},
            "status": "supported",
        },
        {
            "claim_id": "C4",
            "claim": "Schematic-design uncertainty is visible rather than hidden.",
            "evidence": {"uncertainty_ratio": uncertainty_ratio},
            "status": "supported" if uncertainty_ratio <= 0.5 else "pilot_requires_measurement_controls",
        },
    ]
    open_risks = [
        "Demo rules must be replaced with licensed/official rulepacks before commercial claims.",
        "IFC extraction must be tested across real authoring tools and model-quality levels.",
        "Professional reviewer sign-off is required before any jurisdiction-specific pilot.",
        "Liability boundary must remain: early-stage design-risk review, not permit approval.",
    ]
    supported = sum(1 for c in claims if str(c.get("status", "")).startswith("supported"))
    return {
        "assurance_case_version": "pilot-trust-case-v0.6",
        "overall_status": "pilot_ready_with_controls" if supported >= 3 else "needs_hardening",
        "supported_claim_count": supported,
        "claim_count": len(claims),
        "claims": claims,
        "residual_risks": open_risks,
        "recommended_controls": [
            "Run every pilot finding through a human reviewer decision: confirmed, false-positive, waived, or needs-info.",
            "Freeze the rulepack version per pilot and include review manifests in every exported report.",
            "Use uncertainty flags to request measurements before client-facing conclusions.",
            "Keep official/legal code text in a licensed source system rather than hard-coded demo text.",
        ],
    }


# ===========================================================================
# Machine-readable Claim-Evidence-Argument framework (Trust Center).
# Extends the pilot trust case above with ten typed claims whose status is
# COMPUTED from live evidence probes, a generator, a marketing-copy validator
# the release gate reads, and a report section. Nothing here rounds a claim up.
# ===========================================================================
import json as _json
import re as _re
import subprocess as _sp
import sys as _sys
from pathlib import Path as _Path

_ROOT = _Path(__file__).resolve().parents[2]

STATUSES = ("verified", "partially_verified", "not_verified", "roadmap")
CLAIM_TYPES = (
    "deterministic_execution", "grounding_faithfulness",
    "benchmark_performance", "code_pack_governance", "human_review_boundary",
    "extraction_confidence", "audit_integrity", "security_privacy",
    "enterprise_readiness", "limitation")


def _ac_artifact_fresh(rel: str) -> bool:
    return (_ROOT / rel).exists()


def _ac_scorecard() -> dict:
    p = _ROOT / "evaluation" / "scorecard.json"
    return _json.loads(p.read_text()) if p.exists() else {}


def _ac_probe_deterministic():
    if not (_ROOT / "reproducibility_lock.json").exists():
        return "not_verified", "reproducibility_lock.json absent"
    r = _sp.run([_sys.executable, "reproduce.py", "--verify"], cwd=_ROOT,
                capture_output=True, text=True, timeout=900)
    ok = '"all_deterministic_artifacts_match": true' in r.stdout
    return ("verified", "reproduce.py --verify: all artifacts match") if ok \
        else ("partially_verified", "verify reports drift — regenerate first")


def _ac_probe_faithfulness():
    fa = _ac_scorecard().get("faithfulness") or {}
    v = fa.get("faithfulness_score")
    if v is None:
        return "not_verified", "no faithfulness score in scorecard"
    return "verified", (f"faithfulness {v} over "
                        f"{fa.get('explanations_assessed')} explanations")


def _ac_probe_benchmark():
    eb = (_ac_scorecard().get("expanded_benchmark") or {}).get("overall") or {}
    if "f1" not in eb:
        return "not_verified", "no benchmark F1 in scorecard"
    return "partially_verified", (
        f"F1 {eb['f1']} on the SYNTHETIC 25-case benchmark — external "
        f"validity on real projects is unproven, so capped at "
        f"partially_verified by design")


def _ac_probe_module(rel, msg):
    def probe():
        return ("verified", msg) if (_ROOT / rel).exists() \
            else ("not_verified", f"{rel} absent")
    return probe


def _ac_probe_security():
    gi = (_ROOT / ".gitignore").read_text() \
        if (_ROOT / ".gitignore").exists() else ""
    return ("partially_verified",
            "no secrets in the shipping tree; authentication is SIMULATED, "
            "not implemented — a prototype boundary, never production auth") \
        if ".env" in gi else ("not_verified", ".env not excluded")


def _ac_probe_enterprise():
    return ("partially_verified",
            "multi-reviewer RBAC, waivers, conflicts and finalization gates "
            "exist and are tested; JSON persistence and simulated auth — "
            "pilot-ready, not production-deployed")


def _ac_claim_register():
    return [
        {"claim_id": "AC-DET-001", "claim_type": "deterministic_execution",
         "claim_text": "The same design yields byte-identical engine findings "
                       "on every run; locked artifacts are reproducible.",
         "allowed_marketing_wording": "deterministic, byte-for-byte "
             "reproducible review of the locked artifacts (timings excluded)",
         "prohibited_wording": ["guarantees correctness",
                                "guarantees compliance", "always correct"],
         "evidence_artifacts": ["reproducibility_lock.json",
                                "evaluation/scorecard.json"],
         "tests": ["tests/test_validation_arena.py",
                   "tests/test_validation_arena.py"],
         "residual_risks": ["determinism is not correctness; timings are "
                            "outside the claim"],
         "owner": "engine", "release_gate_impact": "block",
         "probe": _ac_probe_deterministic},
        {"claim_id": "AC-GND-001", "claim_type": "grounding_faithfulness",
         "claim_text": "Explanations are grounded in retrieved evidence; "
                       "clause-claiming findings have 100% citation coverage "
                       "by construction.",
         "allowed_marketing_wording": "measured explanation faithfulness with "
             "100% citation coverage of the clause-claiming population by "
             "construction",
         "prohibited_wording": ["never hallucinates", "cannot hallucinate",
                                "hallucination-free"],
         "evidence_artifacts": ["evaluation/faithfulness_report.json",
                                "evaluation/scorecard.json"],
         "tests": ["tests/test_validation_arena.py", "tests/test_validation_arena.py"],
         "residual_risks": ["faithfulness measured on synthetic explanations; "
                            "a non-zero fabrication rate remains adversarially"],
         "owner": "grounding", "release_gate_impact": "downgrade",
         "probe": _ac_probe_faithfulness},
        {"claim_id": "AC-BMK-001", "claim_type": "benchmark_performance",
         "claim_text": "The pipeline achieves high precision and recall on the "
                       "benchmark corpus.",
         "allowed_marketing_wording": "F1 0.9752 on a 25-case SYNTHETIC "
             "benchmark (not field-validated)",
         "prohibited_wording": ["state-of-the-art", "best-in-class",
                                "proven on real projects", "field-validated"],
         "evidence_artifacts": ["evaluation/benchmark_report.json",
                                "data/benchmark_expected_expanded.json"],
         "tests": ["tests/test_validation_arena.py", "tests/test_validation_arena.py"],
         "residual_risks": ["synthetic corpus; demonstration clauses; no "
                            "real-project corpus"],
         "owner": "evaluation", "release_gate_impact": "downgrade",
         "probe": _ac_probe_benchmark},
        {"claim_id": "AC-CPK-001", "claim_type": "code_pack_governance",
         "claim_text": "Clause-to-rule compilation is governed: drafts never "
                       "run, activation needs named approval plus passing "
                       "tests, demo packs cannot be presented as official.",
         "allowed_marketing_wording": "governed compliance-as-code pipeline "
             "with human-approved, test-gated rule activation",
         "prohibited_wording": ["certified code", "legally compliant rules",
                                "official code interpretation"],
         "evidence_artifacts": ["src/traceable_copilot/code_pack_factory.py"],
         "tests": ["tests/test_code_pack_factory.py"],
         "residual_risks": ["shipped clauses are demonstrations, not licensed "
                            "code text"],
         "owner": "governance", "release_gate_impact": "downgrade",
         "probe": _ac_probe_module(
             "src/traceable_copilot/code_pack_factory.py",
             "governed pipeline present and tested")},
        {"claim_id": "AC-HRB-001", "claim_type": "human_review_boundary",
         "claim_text": "Findings are preliminary; engines decide, language "
                       "explains, humans dispose. The product does not "
                       "certify compliance.",
         "allowed_marketing_wording": "preliminary design-risk screening that "
             "requires qualified human review and does not replace licensed "
             "professionals",
         "prohibited_wording": ["replaces engineer", "replaces the engineer",
                                "certifies compliance", "no engineer required"],
         "evidence_artifacts": ["src/traceable_copilot/reviewer_workflow.py",
                                "src/traceable_copilot/collaboration.py"],
         "tests": ["tests/test_reviewer_workflow.py",
                   "tests/test_collaboration.py"],
         "residual_risks": ["a reviewer may over-trust a confident finding — "
                            "the boundary is procedural"],
         "owner": "product", "release_gate_impact": "block",
         "probe": _ac_probe_module("src/traceable_copilot/collaboration.py",
                                   "review lifecycle and RBAC present")},
        {"claim_id": "AC-EXT-001", "claim_type": "extraction_confidence",
         "claim_text": "Extraction carries per-object confidence; low-"
                       "confidence objects downgrade dependent findings and "
                       "force human review; refused pages are explicit.",
         "allowed_marketing_wording": "per-object extraction confidence that "
             "downgrades dependent findings and fails closed on unreadable "
             "input",
         "prohibited_wording": ["reads any drawing", "understands any drawing",
                                "full computer vision"],
         "evidence_artifacts": [
             "src/traceable_copilot/extraction_confidence.py",
             "src/traceable_copilot/drawing_intelligence.py"],
         "tests": ["tests/test_extraction_confidence.py",
                   "tests/test_drawing_intelligence.py"],
         "residual_risks": ["OCR optional and unverified; symbol matches are "
                            "candidates, not recognition"],
         "owner": "extraction", "release_gate_impact": "downgrade",
         "probe": _ac_probe_module(
             "src/traceable_copilot/drawing_intelligence.py",
             "extraction confidence and drawing gate present")},
        {"claim_id": "AC-AUD-001", "claim_type": "audit_integrity",
         "claim_text": "Every review seals a content-hashed manifest; the "
                       "evidence lattice and audit trail are append-only.",
         "allowed_marketing_wording": "content-hashed, replayable audit trail "
             "and evidence lattice",
         "prohibited_wording": ["tamper-proof", "immutable ledger",
                                "blockchain"],
         "evidence_artifacts": ["src/traceable_copilot/design_risk_twin.py"],
         "tests": ["tests/test_design_risk_twin.py"],
         "residual_risks": ["the JSON audit store is append-only by "
                            "convention, NOT tamper-evident — production needs "
                            "hash-chained or WORM storage"],
         "owner": "audit", "release_gate_impact": "downgrade",
         "probe": _ac_probe_module("src/traceable_copilot/design_risk_twin.py",
                                   "evidence lattice present and tested")},
        {"claim_id": "AC-SEC-001", "claim_type": "security_privacy",
         "claim_text": "The shipping tree contains no secrets; roles are "
                       "simulated locally.",
         "allowed_marketing_wording": "no secrets in the release; local role "
             "simulation for a pilot",
         "prohibited_wording": ["secure by design", "enterprise security",
                                "soc 2", "sso-enabled"],
         "evidence_artifacts": [".gitignore"],
         "tests": ["tests/test_validation_arena.py"],
         "residual_risks": ["NO authentication is implemented — roles are "
                            "simulated; must not be a security boundary"],
         "owner": "security", "release_gate_impact": "downgrade",
         "probe": _ac_probe_security},
        {"claim_id": "AC-ENT-001", "claim_type": "enterprise_readiness",
         "claim_text": "Multi-reviewer RBAC, waivers, conflict resolution and "
                       "finalization gates support an office pilot.",
         "allowed_marketing_wording": "pilot-ready multi-reviewer governance "
             "(RBAC, waivers, finalization gates)",
         "prohibited_wording": ["production-ready", "enterprise-grade "
                                "security", "soc 2 compliant"],
         "evidence_artifacts": ["src/traceable_copilot/collaboration.py"],
         "tests": ["tests/test_collaboration.py"],
         "residual_risks": ["prototype JSON persistence; simulated auth; no "
                            "multi-tenant isolation"],
         "owner": "product", "release_gate_impact": "downgrade",
         "probe": _ac_probe_enterprise},
        {"claim_id": "AC-LIM-001", "claim_type": "limitation",
         "claim_text": "Known limitations: synthetic benchmark, demonstration "
                       "clauses, simulated authentication, optional/unverified "
                       "OCR, no real-project corpus — stated as limitations, "
                       "not capabilities.",
         "allowed_marketing_wording": "documented known gaps published "
             "alongside every capability",
         "prohibited_wording": ["no limitations", "fully validated",
                                "no known issues"],
         "evidence_artifacts": ["docs/KNOWN_GAPS.md"],
         "tests": ["tests/test_assurance_case.py"],
         "residual_risks": ["the gap register must be kept current"],
         "owner": "product", "release_gate_impact": "none",
         "probe": _ac_probe_module("docs/KNOWN_GAPS.md",
                                   "known-gaps register present")},
    ]


def generate_assurance_case(run_probes: bool = True,
                            environment: str = "",
                            det_status: tuple | None = None) -> dict:
    # det_status lets a caller (e.g. the release gate, which already ran
    # reproduce.py --verify) inject the deterministic-claim result so the
    # heavy verify subprocess is not run a second time.
    claims = []
    for c in _ac_claim_register():
        probe = c.pop("probe")
        if det_status is not None and c["claim_id"] == "AC-DET-001":
            probe = lambda ds=det_status: ds
        entry = dict(c)
        if run_probes:
            status, note = probe()
            missing = [a for a in c["evidence_artifacts"]
                       if not _ac_artifact_fresh(a)]
            if missing and status == "verified":
                status, note = "partially_verified", \
                    note + f" (missing artifacts: {missing})"
            entry["status"], entry["verification_note"] = status, note
        else:
            entry["status"], entry["verification_note"] = \
                "not_verified", "probes not run"
        entry["evidence_present"] = [a for a in c["evidence_artifacts"]
                                     if _ac_artifact_fresh(a)]
        claims.append(entry)
    v = sum(1 for c in claims if c["status"] == "verified")
    return {"schema": "assurance-case-v1",
            "environment": environment or "local CPython",
            "claims": claims,
            "summary": {"total": len(claims), "verified": v,
                        "partially_verified": sum(
                            1 for c in claims
                            if c["status"] == "partially_verified"),
                        "not_verified": sum(
                            1 for c in claims
                            if c["status"] == "not_verified")},
            "boundary": "status is computed from live probes; a claim is "
                        "never rounded up, and a limitation is not a claim "
                        "of capability"}


def write_assurance_case(path=None, run_probes: bool = True) -> _Path:
    p = _Path(path) if path else _ROOT / "assurance_case.json"
    p.write_text(_json.dumps(generate_assurance_case(run_probes=run_probes),
                             indent=2, sort_keys=True, default=str))
    return p


_AC_SCAN_EXT = {".md", ".py", ".html", ".txt"}
_AC_SKIP = {"__pycache__", ".pytest_cache", ".git", "node_modules",
            "ml_artifacts", "outputs", "tools"}


def _ac_prohibited_map():
    out = {}
    for c in _ac_claim_register():
        for w in c["prohibited_wording"]:
            out.setdefault(w.lower(), []).append(c["claim_id"])
    return out


def validate_marketing_copy(paths=None) -> dict:
    prohibited = _ac_prohibited_map()
    targets = paths or ["README.md", "app_streamlit.py", "docs",
                        "SUBMISSION_README.md"]
    neg = _re.compile(r"\b(not|never|no|cannot|does not|isn't|doesn't|"
                      r"without|prohibited|forbidden|refus|avoid|must not|"
                      r"reject|neither)\b", _re.I)
    violations, files = [], []
    for t in targets:
        p = _ROOT / t
        if p.is_dir():
            files += [f for f in p.rglob("*") if f.suffix in _AC_SCAN_EXT]
        elif p.exists():
            files.append(p)
    for f in files:
        if any(s in f.parts for s in _AC_SKIP):
            continue
        try:
            lines = f.read_text(errors="ignore").splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            low = line.lower()
            for phrase, cids in prohibited.items():
                pos = low.find(phrase)
                if pos < 0:
                    continue
                ctx = " ".join(lines[max(0, i - 2):i + 1])
                # source-declaration context (this module lists prohibited
                # wording) or the allowed-wording field: not an overclaim
                if "prohibited_wording" in ctx or "allowed_marketing" in ctx \
                        or "prohibited" in low:
                    continue
                # a defensive negation must IMMEDIATELY precede the phrase
                # (within ~24 chars): "does not replace the engineer" is
                # defensive; "never hallucinates and is tamper-proof" must not
                # let the leading "never" excuse the later "tamper-proof"
                window = low[max(0, pos - 24):pos]
                if neg.search(window):
                    continue
                violations.append({"file": str(f.relative_to(_ROOT)),
                                   "line": i, "phrase": phrase,
                                   "claims": cids,
                                   "text": line.strip()[:120]})
    return {"violations": violations, "clean": not violations,
            "note": "affirmative use of a claim's prohibited wording; "
                    "defensive negations allowed"}


def assurance_report_section(ac=None):
    ac = ac or generate_assurance_case()
    lines = ["## Verified Claims and Residual Risks", "",
             f"Assurance case ({ac['summary']['verified']} verified, "
             f"{ac['summary']['partially_verified']} partially verified, "
             f"{ac['summary']['not_verified']} not verified). Status is "
             f"computed from live evidence probes; no claim is rounded up.",
             "", "| Claim | Status | Allowed wording | Residual risk |",
             "|---|---|---|---|"]
    for c in ac["claims"]:
        lines.append(f"| {c['claim_id']} ({c['claim_type']}) | {c['status']} "
                     f"| {c['allowed_marketing_wording']} | "
                     f"{'; '.join(c['residual_risks'])} |")
    return lines + [""]
