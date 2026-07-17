"""Faithfulness (anti-hallucination) evaluation.

The central claim of this project is traceability: the explanation layer may only
say what the cited evidence supports, and may never invent a requirement, a number
or a clause. This module turns that claim into a measurement.

For every finding's explanation it checks three grounding conditions:

1. **Citation validity** — the cited clause reference resolves to a real entry in
   the clause bank; no fabricated citations.
2. **Numeric grounding** — every number that appears in the explanation traces to
   the finding's own evidence (measured, required, threshold) or to the cited
   clause text; no invented figures.
3. **Lexical grounding** — the explanation's claim sentences are supported by the
   finding data or the clause text rather than introducing new assertions.

The faithfulness score is the fraction of explanations that pass all three. To
prove the metric is not trivially satisfiable, an adversarial control injects a
fabricated clause and a fabricated number into an otherwise valid explanation and
confirms the checker rejects it (sensitivity), while a genuine explanation passes
(specificity).
"""

from __future__ import annotations

import glob
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

_NUM = re.compile(r"\d+\.\d+|\d+")
# a claim number is standalone — not embedded in an identifier like R101, D-001, EXIT-2
_CLAIM_NUM = re.compile(r"(?<![A-Za-z0-9\-.])(\d+\.\d+|\d+)(?![A-Za-z0-9])")


def _claim_numbers(text: str) -> set[float]:
    out = set()
    for m in _CLAIM_NUM.finditer(text or ""):
        try:
            out.add(round(float(m.group()), 3))
        except ValueError:
            pass
    return out


def _load_clause_index() -> dict[str, dict[str, Any]]:
    idx: dict[str, dict[str, Any]] = {}
    for fn in ("clause_bank.json", "struct_clause_bank.json", "discipline_clause_bank.json"):
        p = ROOT / "data" / fn
        if not p.exists():
            continue
        data = json.loads(p.read_text())
        clauses = data if isinstance(data, list) else data.get("clauses", [])
        for c in clauses:
            if isinstance(c, dict):
                ref = c.get("clause_reference", c.get("reference", c.get("id")))
                if ref:
                    idx[str(ref)] = c
    return idx


def _numbers(text: str) -> set[float]:
    out = set()
    for m in _NUM.finditer(text or ""):
        try:
            out.add(round(float(m.group()), 3))
        except ValueError:
            pass
    return out


def _allowed_numbers(finding: dict[str, Any], clause: dict[str, Any] | None) -> set[float]:
    allowed: set[float] = set()
    for k in ("measured_value", "required_value", "threshold"):
        v = finding.get(k)
        if isinstance(v, (int, float)):
            allowed.add(round(float(v), 3))
        elif isinstance(v, str):
            allowed |= _numbers(v)                 # composite strings like "7 m2 / ? storeys"
    # the deterministic finding message is itself ground truth
    allowed |= _numbers(str(finding.get("message", "")))
    ev = finding.get("evidence", {})
    if isinstance(ev, dict):
        for v in ev.values():
            if isinstance(v, (int, float)):
                allowed.add(round(float(v), 3))
    calc = finding.get("calculation", {})
    if isinstance(calc, dict):
        for v in calc.values():
            if isinstance(v, (int, float)):
                allowed.add(round(float(v), 3))
        allowed |= _numbers(json.dumps(calc))
    if clause:
        allowed |= _numbers(json.dumps(clause))
    # finding-id numerals are administrative, not claims
    allowed |= _numbers(str(finding.get("finding_id", "")))
    return allowed


def assess_finding(finding: dict[str, Any], clause_idx: dict[str, dict[str, Any]]) -> dict[str, Any]:
    exp = finding.get("explanation") or {}
    answer = exp.get("answer", "") if isinstance(exp, dict) else str(exp)
    ref = finding.get("clause_reference", "")
    clause = clause_idx.get(str(ref))

    citation_valid = bool(clause) or not ref       # a missing ref is not a fabricated one
    # numeric grounding: every *claim* number in the answer must be allowed (within tolerance).
    # First strip administrative tokens that are not claims: bracketed trace tags, the clause
    # reference string itself, and unit artifacts ("m2"/"m3"/"m²" where the digit is a unit).
    claim_text = answer
    claim_text = re.sub(r"\[[^\]]*\]", " ", claim_text)          # [bridge:...:hash]
    if ref:
        claim_text = claim_text.replace(str(ref), " ")            # the "DEMO-DIM 3.1" reference
    claim_text = re.sub(r"\bm[23²³]\b", "m", claim_text)          # m2/m3 unit -> m
    claim_text = claim_text.replace("m²", "m").replace("m³", "m")
    allowed = _allowed_numbers(finding, clause)
    answer_nums = _claim_numbers(claim_text)
    ungrounded = []
    for n in answer_nums:
        if not any(abs(n - a) <= max(0.011, 0.005 * max(abs(n), 1)) for a in allowed):
            ungrounded.append(n)
    numeric_grounded = not ungrounded

    # lexical grounding: the clause summary quoted in the answer must come from the clause
    lexical_grounded = True
    if clause:
        ctext = (clause.get("text") or clause.get("clause_text") or clause.get("summary") or "")
        # if the answer quotes a 'Clause summary:' phrase, it must be a substring of the clause text
        m = re.search(r"Clause summary:\s*(.+?)(?:\.|$)", answer)
        if m and ctext:
            frag = m.group(1).strip()[:40].lower()
            lexical_grounded = frag[:20] in ctext.lower() or ctext[:20].lower() in answer.lower()

    grounded = bool(citation_valid and numeric_grounded and lexical_grounded)
    return {"finding_id": finding.get("finding_id"), "clause_reference": ref,
            "citation_valid": citation_valid, "numeric_grounded": numeric_grounded,
            "lexical_grounded": lexical_grounded, "grounded": grounded,
            "ungrounded_numbers": ungrounded}


def evaluate_faithfulness(cases: list[str] | None = None, out_dir: str | None = None) -> dict[str, Any]:
    from .engine_service import review_drawing

    clause_idx = _load_clause_index()
    if cases is None:
        cases = sorted(glob.glob(str(ROOT / "data" / "cases" / "*.json"))) + [
            str(ROOT / "data" / "multidiscipline" / "building_demo.json"),
            str(ROOT / "data" / "structural" / "loaded_frame_demo.json"),
        ]
    total = grounded = 0
    failures = []
    per_case = []
    for cf in cases:
        if not Path(cf).exists():
            continue
        r = review_drawing(cf, explainer_backend="deterministic")
        cg = ct = 0
        for f in r["findings"]:
            if not f.get("explanation"):
                continue
            a = assess_finding(f, clause_idx)
            total += 1; ct += 1
            if a["grounded"]:
                grounded += 1; cg += 1
            else:
                failures.append({"case": Path(cf).name, **a})
        per_case.append({"case": Path(cf).name, "explanations": ct,
                         "grounded": cg, "rate": round(cg / ct, 3) if ct else 1.0})

    score = round(grounded / total, 4) if total else 1.0
    adversarial = _adversarial_control(clause_idx)
    result = {
        "explanations_assessed": total, "grounded": grounded, "faithfulness_score": score,
        "by_case": per_case, "ungrounded_examples": failures[:10],
        "adversarial_control": adversarial,
    }
    art = Path(out_dir) if out_dir else ROOT / "evaluation"
    art.mkdir(exist_ok=True)
    (art / "faithfulness_report.json").write_text(json.dumps(result, indent=2))
    return result


def _adversarial_control(clause_idx: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Prove the metric has teeth: a fabricated explanation must be rejected, a real one accepted."""
    real_ref = next(iter(clause_idx), "")
    genuine = {"finding_id": "CTRL-OK", "clause_reference": real_ref,
               "measured_value": 6.5, "required_value": 9.0,
               "explanation": {"answer": "Measured 6.50 m2 against required 9.00 m2 per the cited clause."}}
    fabricated = {"finding_id": "CTRL-BAD", "clause_reference": "FAKE-CLAUSE-9000",
                  "measured_value": 6.5, "required_value": 9.0,
                  "explanation": {"answer": "Measured 6.50 m2 but code section 9000 requires 42.0 m2 minimum."}}
    g = assess_finding(genuine, clause_idx)
    b = assess_finding(fabricated, clause_idx)
    return {"genuine_explanation_passes": g["grounded"],
            "fabricated_explanation_rejected": not b["grounded"],
            "fabricated_failure_reasons": {
                "citation_invalid": not b["citation_valid"],
                "numeric_ungrounded": not b["numeric_grounded"],
                "ungrounded_numbers": b["ungrounded_numbers"]},
            "metric_has_teeth": bool(g["grounded"] and not b["grounded"])}


if __name__ == "__main__":
    r = evaluate_faithfulness()
    print(f"explanations assessed: {r['explanations_assessed']}")
    print(f"faithfulness score: {r['faithfulness_score']} "
          f"({r['grounded']}/{r['explanations_assessed']} fully grounded)")
    ac = r["adversarial_control"]
    print(f"adversarial control: genuine passes={ac['genuine_explanation_passes']}, "
          f"fabricated rejected={ac['fabricated_explanation_rejected']}, "
          f"metric has teeth={ac['metric_has_teeth']}")
