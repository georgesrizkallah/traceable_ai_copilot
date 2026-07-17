"""LLM-contrast evaluation — properties a deterministic engine provides by construction
that a generative model does not provide by default.

This is the honest version of "how does it compare to an LLM". It does not
fabricate accuracy numbers for a model it cannot run; instead it *measures*, on
the live system, the properties that distinguish a deterministic, grounded engine
from any generative model, and contrasts them with the structural guarantees a
raw LLM can and cannot make:

* **Determinism** — the same design is reviewed many times; every run must
  produce byte-identical findings and evidence hashes. A sampling-based language
  model cannot guarantee this even at temperature zero across versions.
* **Groundedness / citation coverage** — the fraction of findings that carry a
  clause citation. The engine provides 100% coverage of the clause-claiming population by construction (screening and governance findings are declared non-clause-claiming and excluded from that population); a model may answer
  without a verifiable source and may hallucinate one.
* **Auditability** — whether the review reduces to a verifiable cryptographic
  manifest with per-finding inclusion proofs. A model transcript has no such
  object.
* **Numerical correctness** — whether quantitative checks (e.g. Eurocode 2
  capacity) are computed by verified formulae rather than predicted by a model.

The contrast column for the language model states documented, structural
properties of generative systems — not measurements of a specific vendor — and is
labelled as such.
"""

from __future__ import annotations

import time
from typing import Any


def measure_determinism(drawing_path: str, runs: int = 20) -> dict[str, Any]:
    from .engine_service import review_drawing
    signatures = []
    for _ in range(runs):
        r = review_drawing(drawing_path, explainer_backend="deterministic")
        signatures.append(tuple(f.get("evidence_hash") for f in r["findings"]))
    identical = len(set(signatures)) == 1
    return {"runs": runs, "all_identical": identical,
            "distinct_outcomes": len(set(signatures)),
            "determinism_rate": 1.0 if identical else round(1.0 / len(set(signatures)), 3)}


def measure_groundedness(findings: list[dict[str, Any]]) -> dict[str, Any]:
    # Population = findings that claim clause compliance/violation; procedural
    # design-basis notices claim only "not reviewed" and are declared out of
    # population by their explicit finding_type (see design_basis module).
    from src.traceable_copilot.finding_contract import NON_CLAUSE_CLAIMING_TYPES
    pop = [f for f in findings
           if f.get("finding_type") not in NON_CLAUSE_CLAIMING_TYPES]
    n = len(pop)
    cited = sum(1 for f in pop
                if (f.get("explanation") or {}).get("citations") or f.get("clause_reference"))
    return {"findings": n, "with_citation": cited,
            "citation_coverage": round(cited / n, 3) if n else 1.0}


def measure_auditability(findings: list[dict[str, Any]], inputs: dict[str, Any]) -> dict[str, Any]:
    from .audit_trail import (build_manifest, certificate_for_finding, verify_inclusion,
                              verify_manifest)
    m = build_manifest(findings, inputs)
    v = verify_manifest(m, findings, inputs)
    proof_ok = True
    if findings:
        cert = certificate_for_finding(findings, len(findings) // 2, m)
        proof_ok = verify_inclusion(cert["leaf"], cert["inclusion_proof"],
                                    cert["merkle_root_of_findings"])
    return {"manifest_built": bool(m.root), "manifest_verifies": v["verified"],
            "inclusion_proof_verifies": proof_ok, "root": m.root[:16] + "..."}


def measure_numerical_grounding(findings: list[dict[str, Any]]) -> dict[str, Any]:
    computed = sum(1 for f in findings if "calculation" in f)
    return {"quantitative_findings_with_explicit_calculation": computed,
            "note": "These carry the full Eurocode 2 calculation as evidence rather than a "
                    "model-predicted number."}


def run_contrast(drawing_path: str, runs: int = 20) -> dict[str, Any]:
    from .engine_service import review_drawing

    t0 = time.perf_counter()
    r = review_drawing(drawing_path, explainer_backend="deterministic")
    latency = time.perf_counter() - t0
    findings = r["findings"]
    det = measure_determinism(drawing_path, runs=runs)
    grd = measure_groundedness(findings)
    aud = measure_auditability(findings, {"design": r.get("design", {}),
                                          "rules": r.get("summary", {})})
    num = measure_numerical_grounding(findings)

    contrast = [
        {"property": "Reproducibility (same input -> same output)",
         "deterministic_engine": f"measured {det['determinism_rate']*100:.0f}% over {runs} runs",
         "generative_llm": "not guaranteed; sampling and version drift change outputs"},
        {"property": "Citation of a verifiable clause",
         "deterministic_engine": f"measured {grd['citation_coverage']*100:.0f}% coverage",
         "generative_llm": "optional and may be hallucinated; no guarantee a cited clause exists"},
        {"property": "Cryptographic audit trail",
         "deterministic_engine": "Merkle root + signature + per-finding inclusion proofs",
         "generative_llm": "a transcript with no verifiable manifest"},
        {"property": "Quantitative engineering checks",
         "deterministic_engine": "verified EN 1992-1-1 formulae with the calculation as evidence",
         "generative_llm": "numbers predicted token-by-token; not guaranteed dimensionally correct"},
        {"property": "Decision authority",
         "deterministic_engine": "rules decide; the model only narrates retrieved evidence",
         "generative_llm": "the model is the decision-maker, with no separation of powers"},
    ]
    return {
        "drawing": drawing_path,
        "latency_seconds": round(latency, 4),
        "determinism": det, "groundedness": grd, "auditability": aud,
        "numerical_grounding": num,
        "contrast_table": contrast,
        "positioning": "The system is not competing with a language model on fluency; it provides "
                       "the guarantees a regulated compliance workflow requires and that a "
                       "generative model structurally cannot: determinism, verifiable citation, a "
                       "cryptographic audit trail and verified computation. The model is used only "
                       "where it is safe — narrating evidence the retrieval layer already returned.",
    }


if __name__ == "__main__":
    import json
    print(json.dumps(run_contrast("data/structural/loaded_frame_demo.json", runs=10), indent=2))
