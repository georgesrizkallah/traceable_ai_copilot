"""Code Pack Factory — clause-to-rule governance as a product asset.

The platform's oldest concession is that its clause banks are demonstrations.
This module is the governed pipeline that concession implies: uploaded code
sources (licensed texts, client standards, jurisdictional amendments) become
**versioned, testable, human-approved rulepacks** — never loose prompts, and
never silently active.

The governance chain, each link enforced in code rather than requested:

  source (hashed) → clauses (anchored, confidence-labelled, thresholds
  extracted SEPARATELY from prose) → rule candidates (born
  ``draft_requires_professional_review``; the compiler cannot activate
  anything) → human decision (reviewer name AND rationale required;
  append-only history) → generated executable tests (boundary,
  missing-input, unit-conversion, negative control — they RUN, and must
  pass) → activation → execution (only ``active`` rules ever produce
  findings, each carrying its clause id, pack id and source hash).

License honesty is structural: every review records its active code pack —
including the built-in demonstration bank, which is itself modelled as a
pack with ``license_status: demo`` and a computed source hash — and a
demonstration pack **cannot be presented as official**: ``assert_official``
raises, and the report label always carries the demo banner.

Time and identity follow the platform conventions: no wallclocks (timestamps
are reviewer-supplied; versions are content hashes), deterministic ordering,
and the existing v16 candidate compiler's check-type inference is reused
rather than duplicated.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .clause_rule_compiler import infer_check_type

LICENSE_STATUSES = ("demo", "licensed", "authorized", "client_standard",
                    "unlicensed")
APPROVAL_STATES = ("draft", "in_review", "approved", "retired", "superseded")
RULE_STATES = ("draft_requires_professional_review", "approved_pending_tests",
               "active", "rejected")

_CLAUSE_ID_RES = [
    re.compile(r"\b(?:Clause|Cl\.|Section|§|Art\.)\s*([A-Z]?\d+(?:\.\d+){0,4})",
               re.I),
    re.compile(r"\b([A-Z]{1,3}\d{3,4}(?:\.\d+){0,3})\b"),        # R305.1, E3902.2
    re.compile(r"\b(\d+(?:\.\d+){1,4})\b(?=\s*[A-Z(])"),          # 6.3.2.2 Title
]

# thresholds: comparator + value + unit, extracted separately from prose
_THRESHOLD_RE = re.compile(
    r"(?P<comp>not less than|not more than|at least|at most|minimum(?: of)?|"
    r"maximum(?: of)?|no (?:less|more) than|≥|<=|>=|≤)\s*"
    r"(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>mm|cm|m²|m2|m|kPa|MPa|kN|%|percent|minutes?|persons?|exits?|"
    r"lux|dB)\b", re.I)

_COMP_MAP = {"not less than": ">=", "at least": ">=", "minimum": ">=",
             "minimum of": ">=", "no less than": ">=", "≥": ">=", ">=": ">=",
             "not more than": "<=", "at most": "<=", "maximum": "<=",
             "maximum of": "<=", "no more than": "<=", "≤": "<=", "<=": "<="}

_UNIT_TO_BASE = {"mm": ("m", 0.001), "cm": ("m", 0.01), "m": ("m", 1.0),
                 "m2": ("m2", 1.0), "m²": ("m2", 1.0),
                 "kpa": ("kPa", 1.0), "mpa": ("kPa", 1000.0),
                 "%": ("%", 1.0), "percent": ("%", 1.0)}

_QUANTITY_HINTS = [
    ("width_m", ("width", "clear opening", "corridor")),
    ("area_m2", ("area",)),
    ("travel_distance_m", ("travel", "distance")),
    ("height_m", ("height", "headroom")),
    ("bearing_kpa", ("bearing", "pressure")),
]


def _sha(data: bytes | str) -> str:
    b = data.encode() if isinstance(data, str) else data
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------- data model
def new_code_pack(*, jurisdiction: str, authority: str, code_family: str,
                  edition_year: str, effective_date: str = "",
                  license_status: str = "demo",
                  created_by: str = "") -> dict[str, Any]:
    if license_status not in LICENSE_STATUSES:
        raise ValueError(f"license_status must be one of {LICENSE_STATUSES}")
    pack_id = re.sub(r"[^a-z0-9]+", "-",
                     f"{jurisdiction}-{code_family}-{edition_year}".lower()
                     ).strip("-")
    return {"pack_id": pack_id, "jurisdiction": jurisdiction,
            "authority": authority, "code_family": code_family,
            "edition_year": str(edition_year),
            "effective_date": effective_date,
            "source_document_hash": None,
            "license_status": license_status,
            "amendment_overlays": [], "approval_state": "draft",
            "retired": False, "superseded_by": None,
            "created_by": created_by,
            "clauses": [], "candidate_rules": [], "approval_history": []}


def pack_label(pack: dict[str, Any]) -> str:
    base = (f"{pack['pack_id']} — {pack['authority']} {pack['code_family']} "
            f"{pack['edition_year']} ({pack['approval_state']})")
    if pack.get("license_status") != "licensed" \
            and pack.get("license_status") != "authorized":
        base += (" — DEMONSTRATION / NOT LICENSED CODE TEXT: illustrative "
                 "only, not the adopted code, confers no compliance status")
    return base


def assert_official(pack: dict[str, Any]) -> None:
    """A demonstration or unlicensed pack can never be presented as official."""
    if pack.get("license_status") not in ("licensed", "authorized"):
        raise ValueError(
            f"pack {pack.get('pack_id')} has license_status="
            f"{pack.get('license_status')!r} and cannot be presented as an "
            f"official/adopted code source")


# --------------------------------------------------------- clause ingestion
def ingest_clause_source(pack: dict[str, Any], source: str | Path,
                         source_name: str = "") -> dict[str, Any]:
    """Upload a clause source (PDF path, text path, JSON path, or raw text).
    Chunks by candidate clause id, extracts thresholds separately from the
    prose, detects units, preserves page/anchor, labels confidence."""
    text_pages: list[tuple[int, str, list[dict[str, Any]]]] = []
    src = str(source)
    try:
        p = Path(src)
        is_file = "\n" not in src and len(src) < 4096 and p.exists()
    except OSError:
        p, is_file = Path("."), False
    if is_file and p.suffix.lower() == ".pdf":
        import pdfplumber
        raw = p.read_bytes()
        with pdfplumber.open(str(p)) as pdf:
            for i, page in enumerate(pdf.pages, 1):
                words = page.extract_words() or []
                text_pages.append((i, " ".join(w["text"] for w in words),
                                   words))
        confidence, method = "medium", "pdfplumber vector text"
    elif is_file and p.suffix.lower() == ".json":
        raw = p.read_bytes()
        data = json.loads(raw)
        for i, c in enumerate(data.get("clauses", data), 1):
            text_pages.append((i, f"{c.get('id', '')} {c.get('text', '')}", []))
        confidence, method = "high", "structured JSON"
    elif is_file:
        raw = p.read_bytes()
        text_pages = [(1, raw.decode(errors="ignore"), [])]
        confidence, method = "high", "plain text"
    else:
        raw = str(source).encode()
        text_pages = [(1, str(source), [])]
        confidence, method = "high", "inline text"

    pack["source_document_hash"] = _sha(raw)
    pack["source_name"] = source_name or (p.name if is_file else "inline")
    clauses: list[dict[str, Any]] = []
    for page_no, text, _words in text_pages:
        # chunk by clause-id occurrences
        ids: list[tuple[int, str]] = []
        for rx in _CLAUSE_ID_RES:
            ids += [(m.start(), m.group(1)) for m in rx.finditer(text)]
        ids.sort()
        seen: set[str] = set()
        spans = [(pos, cid) for pos, cid in ids if not
                 (cid in seen or seen.add(cid))]
        for k, (pos, cid) in enumerate(spans):
            end = spans[k + 1][0] if k + 1 < len(spans) else len(text)
            prose = text[pos:end].strip()
            thresholds = []
            for m in _THRESHOLD_RE.finditer(prose):
                unit_raw = m.group("unit").lower().rstrip("s")
                base_unit, factor = _UNIT_TO_BASE.get(unit_raw,
                                                      (m.group("unit"), 1.0))
                value = float(m.group("value").replace(",", "."))
                quantity = next((q for q, kws in _QUANTITY_HINTS
                                 if any(w in prose.lower() for w in kws)),
                                None)
                thresholds.append({
                    "value": value, "unit": m.group("unit"),
                    "comparator": _COMP_MAP.get(m.group("comp").lower(),
                                                m.group("comp")),
                    "base_value": round(value * factor, 6),
                    "base_unit": base_unit,
                    "quantity_hint": quantity,
                    "matched_text": m.group(0)})
            clauses.append({
                "clause_id": cid, "prose": prose[:1200],
                "thresholds": thresholds,
                "anchor": {"source": pack["source_name"], "page": page_no,
                           "char_offset": pos},
                "extraction_confidence": confidence,
                "extraction_method": method})
    pack["clauses"] = clauses
    pack["clause_index_version"] = _sha(json.dumps(
        [(c["clause_id"], len(c["thresholds"])) for c in clauses]))[:16]
    return {"clauses": len(clauses),
            "with_thresholds": sum(1 for c in clauses if c["thresholds"]),
            "confidence": confidence, "method": method,
            "source_hash": pack["source_document_hash"]}


# ---------------------------------------------------- candidate compiler
def compile_candidates(pack: dict[str, Any]) -> list[dict[str, Any]]:
    """Draft deterministic rule candidates from clauses whose thresholds are
    structured. Every candidate is born draft_requires_professional_review;
    this function is structurally incapable of activating anything."""
    out = []
    for n, clause in enumerate(c for c in pack["clauses"] if c["thresholds"]):
        th = clause["thresholds"][0]
        check_type, inf_conf = infer_check_type(clause["prose"])
        rid = f"CPK-{pack['pack_id']}-{n + 1:03d}"
        out.append({
            "rule_id": rid,
            "state": "draft_requires_professional_review",
            "active": False,
            "clause_id": clause["clause_id"],
            "source_clause_reference": f"{pack['pack_id']} "
                                       f"{clause['clause_id']}",
            "source_hash": pack["source_document_hash"],
            "source_anchor": clause["anchor"],
            "check_type_inferred": check_type,
            "inference_confidence": inf_conf,
            "required_inputs": [th["quantity_hint"] or "measured_value"],
            "threshold": {k: th[k] for k in ("value", "unit", "comparator",
                                             "base_value", "base_unit")},
            "quantity": th["quantity_hint"] or "measured_value",
            "applicability": clause["prose"][:200],
            "failure_mode": f"measured {th['quantity_hint'] or 'value'} "
                            f"violates {th['comparator']} {th['value']} "
                            f"{th['unit']} per clause {clause['clause_id']}",
            "test_cases": [],
            "tests_passed": False,
            "approval_history": []})
    pack["candidate_rules"] = out
    return out


# ------------------------------------------------- approval workflow
def decide_candidate(pack: dict[str, Any], rule_id: str, decision: str,
                     reviewer: str, rationale: str,
                     revision: dict[str, Any] | None = None,
                     timestamp: str | None = None) -> dict[str, Any]:
    if decision not in ("approve", "reject", "revise"):
        raise ValueError("decision must be approve, reject or revise")
    if not reviewer.strip() or not rationale.strip():
        raise ValueError("a candidate decision requires a named reviewer AND "
                         "a rationale — governance without reasons is theatre")
    rule = next(r for r in pack["candidate_rules"] if r["rule_id"] == rule_id)
    prev = rule["state"]
    if decision == "approve":
        rule["state"] = "approved_pending_tests"
    elif decision == "reject":
        rule["state"] = "rejected"
        rule["active"] = False
    else:
        for k, v in (revision or {}).items():
            if k in ("threshold", "quantity", "required_inputs",
                     "applicability"):
                rule[k] = v
        rule["state"] = "draft_requires_professional_review"
        rule["tests_passed"] = False
        rule["test_cases"] = []
    entry = {"timestamp": timestamp, "reviewer": reviewer,
             "decision": decision, "rationale": rationale,
             "previous_state": prev, "new_state": rule["state"]}
    rule["approval_history"] = list(rule["approval_history"]) + [entry]
    pack["approval_history"] = list(pack["approval_history"]) + [
        {**entry, "rule_id": rule_id}]
    return rule


# ---------------------------------------------- executable test generation
def _evaluate(rule: dict[str, Any], measured: float | None,
              unit: str | None = None) -> str:
    """The tiny deterministic interpreter shared by generated tests and pack
    execution: pass / fail / missing_information."""
    if measured is None:
        return "missing_information"
    th = rule["threshold"]
    v = float(measured)
    if unit and unit.lower() in _UNIT_TO_BASE:
        base_unit, factor = _UNIT_TO_BASE[unit.lower()]
        if base_unit != th["base_unit"]:
            return "missing_information"   # incomparable units: refuse
        v = v * factor
    else:
        v = v * _UNIT_TO_BASE.get(str(th["unit"]).lower().rstrip("s"),
                                  (None, 1.0))[1] if unit is None else v
    limit = th["base_value"]
    ok = v >= limit if th["comparator"] == ">=" else v <= limit
    return "pass" if ok else "fail"


def generate_rule_tests(rule: dict[str, Any]) -> list[dict[str, Any]]:
    th = rule["threshold"]
    eps = max(abs(th["base_value"]) * 0.01, 1e-6)
    below, above = th["base_value"] - eps, th["base_value"] + eps
    fail_side = below if th["comparator"] == ">=" else above
    pass_side = above if th["comparator"] == ">=" else below
    alt_unit, alt_value = None, None
    if th["base_unit"] == "m" and str(th["unit"]).lower() != "mm":
        alt_unit, alt_value = "mm", pass_side * 1000.0
    elif th["base_unit"] == "m":
        alt_unit, alt_value = "m", pass_side
    tests = [
        {"name": "boundary_exact", "measured": th["base_value"],
         "unit": th["base_unit"], "expect": "pass"},
        {"name": "boundary_violation", "measured": fail_side,
         "unit": th["base_unit"], "expect": "fail"},
        {"name": "boundary_compliant", "measured": pass_side,
         "unit": th["base_unit"], "expect": "pass"},
        {"name": "missing_input", "measured": None, "unit": None,
         "expect": "missing_information"},
        {"name": "negative_control_far_compliant",
         "measured": pass_side * (10 if th["comparator"] == ">=" else 0.1),
         "unit": th["base_unit"], "expect": "pass"},
    ]
    if alt_unit:
        tests.append({"name": "unit_conversion", "measured": alt_value,
                      "unit": alt_unit, "expect": "pass"})
    rule["test_cases"] = tests
    return tests


def run_generated_tests(rule: dict[str, Any]) -> dict[str, Any]:
    results = []
    for t in rule.get("test_cases", []):
        got = _evaluate(rule, t["measured"], t["unit"])
        results.append({**t, "got": got, "ok": got == t["expect"]})
    rule["tests_passed"] = bool(results) and all(r["ok"] for r in results)
    return {"total": len(results),
            "passed": sum(1 for r in results if r["ok"]),
            "all_passed": rule["tests_passed"], "results": results}


def activate_rule(pack: dict[str, Any], rule_id: str) -> dict[str, Any]:
    rule = next(r for r in pack["candidate_rules"] if r["rule_id"] == rule_id)
    if rule["state"] != "approved_pending_tests":
        raise ValueError(f"{rule_id} is {rule['state']!r}: activation requires "
                         f"prior professional approval")
    if not rule.get("test_cases"):
        raise ValueError(f"{rule_id} has no generated tests: activation "
                         f"requires boundary, missing-input, unit and "
                         f"negative-control tests")
    if not rule.get("tests_passed"):
        raise ValueError(f"{rule_id}: generated tests have not all passed")
    rule["state"] = "active"
    rule["active"] = True
    return rule


# --------------------------------------------------------- pack execution
def run_pack_rules(design: dict[str, Any],
                   pack: dict[str, Any]) -> list[dict[str, Any]]:
    """Execute ONLY active rules. Drafts, approved-pending-tests and rejected
    candidates are structurally excluded — the loop never sees them."""
    findings = []
    i = 0
    for rule in pack.get("candidate_rules", []):
        if not rule.get("active") or rule.get("state") != "active":
            continue
        q = rule["quantity"]
        # entity resolution: rooms for areas, doors for widths, else design
        targets: list[tuple[str, dict[str, Any]]]
        if q == "width_m":
            targets = [(str(d.get("id")), d) for d in design.get("doors") or []]
        elif q == "area_m2":
            targets = [(str(r.get("id")), r) for r in design.get("rooms") or []]
        else:
            targets = [("design", design)]
        for eid, obj in targets:
            i += 1
            measured = obj.get(q)
            verdict = _evaluate(rule, measured,
                                rule["threshold"]["base_unit"]
                                if measured is not None else None)
            finding = {
                "finding_id": f"CPK-{i:03d}", "rule_id": rule["rule_id"],
                "discipline": "building_compliance",
                "element": {"id": eid, "type": q.split("_")[0]},
                "status": {"pass": "pass", "fail": "fail",
                           "missing_information": "info"}[verdict],
                "severity": ("High" if verdict == "fail" else
                             "Medium" if verdict == "missing_information"
                             else "none"),
                "human_reviewer_required": True,
                "clause_reference": rule["source_clause_reference"],
                "measured_value": measured,
                "required_value": f"{rule['threshold']['comparator']} "
                                  f"{rule['threshold']['value']} "
                                  f"{rule['threshold']['unit']}",
                "calculation": {"threshold": rule["threshold"],
                                "source_hash": rule["source_hash"],
                                "pack_id": pack["pack_id"]},
                "source_anchor": rule.get("source_anchor"),
                "explanation": {"answer":
                    f"Clause {rule['clause_id']} of {pack['pack_id']} requires "
                    f"{rule['quantity'].replace('_', ' ')} "
                    f"{rule['threshold']['comparator']} "
                    f"{rule['threshold']['value']} {rule['threshold']['unit']}; "
                    f"measured {measured}. "
                    + ("[Demonstration pack — not licensed code text.]"
                       if pack.get("license_status") not in
                       ("licensed", "authorized") else
                       "[Human review required before reliance.]")},
                "recommended_action": rule["failure_mode"]
                if verdict == "fail" else "No action required.",
            }
            if verdict == "missing_information":
                finding["finding_type"] = "missing_information"
            findings.append(finding)
    return findings


# ------------------------------------------- amendment / impact analysis
def diff_code_packs(old: dict[str, Any], new: dict[str, Any],
                    reviews: list[dict[str, Any]] | None = None
                    ) -> dict[str, Any]:
    o = {c["clause_id"]: c for c in old.get("clauses", [])}
    n = {c["clause_id"]: c for c in new.get("clauses", [])}
    added = sorted(set(n) - set(o))
    removed = sorted(set(o) - set(n))
    changed = []
    for cid in sorted(set(o) & set(n)):
        to = [(t["comparator"], t["value"], t["unit"])
              for t in o[cid]["thresholds"]]
        tn = [(t["comparator"], t["value"], t["unit"])
              for t in n[cid]["thresholds"]]
        if to != tn:
            changed.append({"clause_id": cid, "old_thresholds": to,
                            "new_thresholds": tn})
        elif o[cid]["prose"] != n[cid]["prose"]:
            changed.append({"clause_id": cid, "prose_changed": True,
                            "old_thresholds": to, "new_thresholds": tn})
    touched = {c["clause_id"] for c in changed} | set(removed)
    affected_rules = sorted(
        r["rule_id"] for p in (old, new)
        for r in p.get("candidate_rules", [])
        if r.get("clause_id") in touched)
    queue = []
    for rev in reviews or []:
        proj = ((rev.get("design") or {}).get("project") or {}).get(
            "name", "unknown")
        hits = [f.get("finding_id") for f in rev.get("findings", [])
                if any(str(f.get("clause_reference", "")).endswith(cid)
                       or cid in str(f.get("clause_reference", ""))
                       for cid in touched)]
        if hits:
            queue.append({"project": proj, "findings": hits,
                          "reason": f"cites clause(s) changed between "
                                    f"{old['pack_id']} and {new['pack_id']}"})
    return {"added_clauses": added, "removed_clauses": removed,
            "changed_clauses": changed,
            "affected_rules": sorted(set(affected_rules)),
            "re_review_queue": queue,
            "summary": {"added": len(added), "removed": len(removed),
                        "changed": len(changed),
                        "affected_rules": len(set(affected_rules)),
                        "projects_to_re_review": len(queue)}}


# ------------------------------------------------- builtin-demo descriptor
def builtin_demo_pack_descriptor(root: str | Path) -> dict[str, Any]:
    """The shipped demonstration clause banks, represented honestly as a pack:
    demo license, computed source hash, so every review records what it ran
    against — including this one."""
    root = Path(root)
    h = hashlib.sha256()
    for f in sorted(root.glob("data/*clause*.json")):
        h.update(f.read_bytes())
    return {"pack_id": "builtin-demo-clause-banks",
            "authority": "CodeTrace demonstration",
            "code_family": "demonstration clause banks",
            "edition_year": "n/a", "license_status": "demo",
            "approval_state": "approved",
            "source_document_hash": h.hexdigest()}


def save_pack(pack: dict[str, Any], path: str | Path) -> Path:
    p = Path(path)
    p.write_text(json.dumps(pack, indent=2, sort_keys=True, default=str))
    return p


def load_pack(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text())
