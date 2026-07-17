"""Drawing/BIM Extraction Confidence and Human Confirmation.

The deterministic engines are only as reliable as the extracted model: a
correctly reviewed wrong input is still a wrong review. This module makes
extraction uncertainty a first-class, reviewable, auditable object — the
platform's core trust statement made operational:

    **The system can only review the extracted model. Extraction must be
    checked by a human reviewer before professional reliance.**

Every extracted object (rooms, doors, corridors/stairs/exits where present,
walls, grids, columns, beams, slabs, footings and their soil parameters,
site/transport elements, annotations and dimensions) gets a ledger record
carrying source, method, a confidence grade, warnings, its human-confirmation
state, and the checks and findings it affects. Confidence derivation is
deterministic and documented:

* **Method** comes from the ingestion record: a structured JSON case is
  ``structured_input`` (user-provided → high confidence by default); a DXF
  vector extraction is ``dxf_vector`` and inherits the ingestion grade as its
  base.
* **Per-object completeness** adjusts the base downward, never upward: a door
  without a width, a room without a use label or area, a member without
  actions, a footing without soil parameters each drop one grade (a door
  without width drops to ``low`` outright — egress rides on it).
* An explicit ``extraction`` block on the object ({confidence, method,
  warnings, source}) overrides the derivation — this is the canonical-model
  extension point the ingestion parsers and external tools write to.

Human confirmation states: ``confirmed`` (removes downgrades — but never
raises a finding above the ingestion grade), ``rejected`` (every dependent
finding is marked ``extraction_invalidated``, dropped to low confidence and
forced to human review — engineering *status* stays untouched, per the
platform's authority rule), ``modified`` (the corrected value is patched into
the model **before the engines run**, so the rules genuinely re-run on the
human's value rather than annotating a stale result). Confirmation keys are
the stable composite ``object_type:object_id`` so they survive re-runs;
``last_modified`` is confirmation-supplied metadata, never a clock — the
bit-for-bit replay guarantee forbids wallclocks in the review path, and the
ledger carries a content-hash version instead.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

_GRADES = ("high", "medium", "low", "unknown")
_STATES = ("no", "yes", "rejected", "modified")
_DOWN = {"high": "medium", "medium": "low", "low": "low", "unknown": "unknown"}

# object type → (design collection, affected rule families, critical-by-type)
_TYPES: list[tuple[str, str, tuple[str, ...], bool]] = [
    ("room", "rooms", ("DIM-", "OCC-", "EG-", "ROOM-", "ENV-", "MEP-", "LAY-"), True),
    ("door", "doors", ("EG-", "ACC-", "COORD-", "LAY-"), True),
    ("member", "members", ("ST-", "STR-GLOBAL-"), False),
    ("steel_member", "steel_members", ("STL-", "STR-GLOBAL-"), False),
    ("connection", "connections", ("STL-",), False),
    ("footing", "foundations", ("GEO-", "FND-"), True),
    ("road_access", "site_access_points", ("TRA-",), False),
    ("internal_road", "internal_roads", ("TRA-",), False),
    ("pedestrian_route", "pedestrian_routes", ("TRA-",), False),
    ("annotation", "annotations", (), False),
    ("dimension", "dimensions", (), False),
]


def _derive_confidence(otype: str, obj: dict[str, Any], base: str) -> tuple[str, list[str]]:
    """Completeness adjustments — downward only — with the reasons recorded."""
    conf, warns = base, []
    if otype == "door" and not any(obj.get(k) for k in ("width_m", "width", "width_mm")):
        return "low", ["door width not extracted — egress checks ride on it"]
    if otype == "room":
        if not obj.get("use"):
            conf, warns = _DOWN[conf], warns + ["room use label not extracted"]
        if not (obj.get("area") or obj.get("area_m2")):
            conf, warns = _DOWN[conf], warns + ["room area not extracted"]
    if otype in ("member", "steel_member") and not obj.get("actions"):
        conf, warns = _DOWN[conf], warns + ["design actions not extracted"]
    if otype == "footing" and not obj.get("soil"):
        conf, warns = _DOWN[conf], warns + ["soil parameters not attached"]
    return conf, warns


def build_extraction_ledger(design: dict[str, Any],
                            source_file: str | None = None) -> dict[str, Any]:
    d = design or {}
    ing = d.get("ingestion") or {}
    src_type = str(ing.get("source_type") or ing.get("source") or "unknown")
    structured = "json" in src_type or src_type == "structured_input"
    method = "structured_input" if structured else (src_type or "unknown")
    base = "high" if structured else str(ing.get("confidence") or "unknown")
    records: list[dict[str, Any]] = []
    for otype, coll, families, critical in _TYPES:
        for obj in d.get(coll) or []:
            oid = str(obj.get("id", f"{coll}_{len(records)}"))
            meta = obj.get("extraction") or {}
            conf, warns = _derive_confidence(otype, obj, base)
            if meta.get("confidence") in _GRADES:
                conf, warns = meta["confidence"], list(meta.get("warnings") or [])
            value = {k: v for k, v in obj.items()
                     if k not in ("extraction",) and not k.startswith("_")}
            records.append({
                "object_id": f"{otype}:{oid}",
                "object_type": otype,
                "source_file": meta.get("source") or source_file or src_type,
                "source_page_or_layer": meta.get("layer") or obj.get("layer"),
                "source_location": meta.get("location") or obj.get("position"),
                "extracted_value": value,
                "extraction_method": meta.get("method") or method,
                "extraction_confidence": conf,
                "extraction_warnings": warns,
                "human_confirmed": "yes" if structured else "no",
                "reviewer_note": "",
                "last_modified": None,
                "affects_checks": list(families),
                "affects_findings": [],
                "critical_type": critical,
            })
    records.sort(key=lambda r: r["object_id"])
    version = hashlib.sha256(json.dumps(
        [(r["object_id"], r["extraction_confidence"], r["human_confirmed"])
         for r in records]).encode()).hexdigest()[:16]
    return {"records": records, "version": version,
            "source_grade": base, "method": method,
            "trust_statement": "The system can only review the extracted "
                               "model. Extraction must be checked by a human "
                               "reviewer before professional reliance."}


def apply_confirmations(design: dict[str, Any], ledger: dict[str, Any],
                        confirmations: dict[str, dict[str, Any]] | None) -> None:
    """Apply human review actions. ``modified`` patches the corrected value
    into the design model — callers apply confirmations BEFORE the engines run,
    so rules genuinely re-run on the human's value."""
    if not confirmations:
        return
    coll_by_type = {t: c for t, c, _f, _cr in _TYPES}
    for rec in ledger["records"]:
        patch = confirmations.get(rec["object_id"])
        if not patch:
            continue
        state = patch.get("status")
        if state in _STATES:
            rec["human_confirmed"] = state
        if patch.get("note"):
            rec["reviewer_note"] = str(patch["note"])
        if patch.get("last_modified"):
            rec["last_modified"] = str(patch["last_modified"])
        if state == "modified" and isinstance(patch.get("value"), dict):
            otype, _, oid = rec["object_id"].partition(":")
            for obj in design.get(coll_by_type[otype], []) or []:
                if str(obj.get("id")) == oid:
                    obj.update(patch["value"])
                    rec["extracted_value"] = {
                        k: v for k, v in obj.items()
                        if k != "extraction" and not k.startswith("_")}
        if state == "yes":
            rec["extraction_confidence"] = "high"
            rec["extraction_warnings"] = [
                w + " [human-confirmed]" for w in rec["extraction_warnings"]]
    # version reflects the reviewed state (audit-visible)
    ledger["version"] = hashlib.sha256(json.dumps(
        [(r["object_id"], r["extraction_confidence"], r["human_confirmed"],
          r["reviewer_note"]) for r in ledger["records"]]).encode()).hexdigest()[:16]


def _dependents(ledger: dict[str, Any], finding: dict[str, Any]
                ) -> list[dict[str, Any]]:
    """Element-level linking where the finding names a ledger object; aggregate
    linking otherwise. An egress finding elementized to "exits" depends on
    EVERY door — a finding whose element is not itself an extracted object, but
    whose rule family matches a record's affects_checks, rides on the whole
    class of those objects."""
    rid = str(finding.get("rule_id", ""))
    fid = str((finding.get("element") or {}).get("id", ""))
    oids = {rec["object_id"].partition(":")[2] for rec in ledger["records"]}
    aggregate = fid not in oids
    out = []
    for rec in ledger["records"]:
        _otype, _, oid = rec["object_id"].partition(":")
        if not any(rid.startswith(p) for p in rec["affects_checks"]):
            continue
        if oid == fid or aggregate:
            out.append(rec)
    return out


def link_and_downgrade(findings: list[dict[str, Any]],
                       ledger: dict[str, Any]) -> dict[str, Any]:
    """Behaviors 1, 3, 6, 7: link findings to the objects they ride on; label
    extraction reliability; downgrade on low/unknown unconfirmed objects;
    invalidate on rejection — engineering status is never touched."""
    for f in findings:
        deps = _dependents(ledger, f)
        if not deps:
            continue
        f["extraction_object_ids"] = [r["object_id"] for r in deps]
        # visual evidence anchor: where on the source the primary dependent
        # object came from (file / page-or-layer / coordinates), when known
        primary = deps[0]
        if primary.get("source_location") or primary.get("source_page_or_layer"):
            f["source_anchor"] = {
                "source_file": primary.get("source_file"),
                "page_or_layer": primary.get("source_page_or_layer"),
                "location": primary.get("source_location")}
        for r in deps:
            r["affects_findings"].append(f.get("finding_id"))
        if any(r["human_confirmed"] == "rejected" for r in deps):
            f["extraction_invalidated"] = True
            f["extraction_reliability"] = "rejected-source"
            f["confidence"] = "low"
            f["human_reviewer_required"] = True
            continue
        weak = [r for r in deps if r["human_confirmed"] not in ("yes", "modified")
                and r["extraction_confidence"] in ("low", "unknown")]
        if weak:
            f["extraction_reliability"] = "insufficient"
            # both confidence conventions are downgraded: the compact schema's
            # string grades drop one grade; the architectural schema's numeric
            # confidence is scaled by 0.6 (deterministic, downward only)
            conf = f.get("confidence")
            if isinstance(conf, str):
                f["confidence"] = _DOWN.get(conf, conf)
            elif isinstance(conf, (int, float)):
                f["confidence"] = round(float(conf) * 0.6, 3)
            f["human_reviewer_required"] = True
        elif all(r["human_confirmed"] in ("yes", "modified") for r in deps):
            f["extraction_reliability"] = "human-confirmed"
        else:
            f["extraction_reliability"] = "machine-extracted"
    return ledger


def extraction_rollup(ledger: dict[str, Any],
                      findings: list[dict[str, Any]]) -> dict[str, Any]:
    recs = ledger["records"]
    high_sev_ids = {str((f.get("element") or {}).get("id"))
                    for f in findings
                    if str(f.get("severity", "")).lower() in ("critical", "high")}
    needs_confirmation = [
        r["object_id"] for r in recs
        if r["human_confirmed"] == "no"
        and (r["extraction_confidence"] in ("low", "unknown")
             or r["critical_type"]
             or r["object_id"].split(":", 1)[1] in high_sev_ids)]
    critical_on_unconfirmed = sum(
        1 for f in findings
        if str(f.get("severity", "")).lower() in ("critical", "high")
        and f.get("extraction_reliability") in ("insufficient",
                                                "machine-extracted"))
    return {"objects": len(recs),
            "anchored_objects": sum(1 for r in recs
                                    if r.get("source_location")
                                    or r.get("source_page_or_layer")),
            "by_confidence": {g: sum(1 for r in recs
                                     if r["extraction_confidence"] == g)
                              for g in _GRADES},
            "confirmed": sum(1 for r in recs if r["human_confirmed"] == "yes"),
            "modified": sum(1 for r in recs if r["human_confirmed"] == "modified"),
            "rejected": sum(1 for r in recs if r["human_confirmed"] == "rejected"),
            "needs_confirmation": needs_confirmation,
            "high_severity_on_unconfirmed": critical_on_unconfirmed,
            "version": ledger["version"],
            "trust_statement": ledger["trust_statement"]}
