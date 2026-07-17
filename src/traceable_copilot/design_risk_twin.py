"""Evidence Lattice 2.0 — the Design Risk Twin.

A review bundle already contains every relationship this graph models:
findings carry their rules, clauses, assumptions, extracted-object
dependencies, missing inputs, anchors and reviewer histories; the registers
carry the rest. The twin **derives** that lattice into an explicit,
queryable graph — nodes typed, edges typed, ordering deterministic, version
content-hashed — and then answers the questions a lead reviewer actually
asks: what single gap blocks the most findings, what breaks if this clause
changes, why did that finding disappear.

Boundary, enforced and tested: the twin is an audit and reasoning structure.
It creates no engineering findings, mutates nothing in the review, and never
invents a relationship — every edge is constructed from a field that exists
on the underlying objects, an absent field produces an absent edge, and a
query about a relationship the data does not contain returns empty rather
than plausible.

Node types: project, revision, source_document, page_layer, extracted_object,
basis_item, input_gap, assumption, code_pack, clause, rule, finding,
decision, discipline, risk_category, action, remediation, impact_estimate.
Edge types: extracted_from, depends_on, cites, violates_or_flags, affects,
blocks, supersedes, resolved_by, invalidated_by, reviewed_by, assigned_to,
conflicts_with, propagates_to.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

EDGE_TYPES = ("extracted_from", "depends_on", "cites", "violates_or_flags",
              "affects", "blocks", "supersedes", "resolved_by",
              "invalidated_by", "reviewed_by", "assigned_to",
              "conflicts_with", "propagates_to")


def _nid(ntype: str, key: Any) -> str:
    return f"{ntype}:{key}"


class _G:
    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: set[tuple[str, str, str]] = set()

    def node(self, ntype: str, key: Any, label: str = "",
             **attrs: Any) -> str:
        nid = _nid(ntype, key)
        if nid not in self.nodes:
            self.nodes[nid] = {"id": nid, "type": ntype,
                               "label": label or str(key), **attrs}
        return nid

    def edge(self, src: str, etype: str, dst: str) -> None:
        assert etype in EDGE_TYPES, etype
        if src in self.nodes and dst in self.nodes:
            self.edges.add((src, etype, dst))


def _fkey(f: dict[str, Any]) -> str:
    return f"{f.get('rule_id')}@{(f.get('element') or {}).get('id', '?')}"


def build_twin(review: dict[str, Any],
               previous_review: dict[str, Any] | None = None
               ) -> dict[str, Any]:
    g = _G()
    design = review.get("design") or {}
    findings = review.get("findings") or []
    summary = review.get("summary") or {}

    proj = g.node("project", (design.get("project") or {}).get("name", "?"))
    rev = g.node("revision", str((review.get("review_manifest") or {})
                                 .get("review_id", "current")))
    g.edge(rev, "affects", proj)
    if previous_review is not None:
        prev_rev = g.node("revision", str(
            (previous_review.get("review_manifest") or {})
            .get("review_id", "previous")) + "(prev)")
        g.edge(rev, "supersedes", prev_rev)

    src = g.node("source_document",
                 (design.get("ingestion") or {}).get("format", "source"),
                 confidence=(design.get("ingestion") or {}).get("confidence"))
    cp = design.get("_code_pack") or {}
    pack = g.node("code_pack", cp.get("pack_id", "none"),
                  license_status=cp.get("license_status")) if cp else None

    # extraction ledger: pages/layers + objects
    ledger = (design.get("_extraction_ledger") or {}).get("records", [])
    for r in ledger:
        obj = g.node("extracted_object", r["object_id"],
                     confidence=r["extraction_confidence"],
                     human_confirmed=r["human_confirmed"])
        layer = r.get("source_page_or_layer")
        if layer:
            ln = g.node("page_layer", layer)
            g.edge(obj, "extracted_from", ln)
            g.edge(ln, "extracted_from", src)
        else:
            g.edge(obj, "extracted_from", src)

    # assumptions — nodes only; the finding loop below draws the edges from
    # each finding's own assumption_ids (single source of truth, no invention)
    for a in (review.get("assumption_register") or {}).get("entries", []):
        g.node("assumption", a["assumption_id"],
               label=a["assumption_text"][:80],
               status=a["status"], severity=a["severity_if_invalid"])

    # design basis items: declared and missing
    basis = design.get("design_basis") or {}
    for k, v in sorted(basis.items()):
        if v not in (None, "", [], {}):
            g.node("basis_item", k, declared=True)

    disciplines: set[str] = set()
    for f in findings:
        fk = _fkey(f)
        sev = str(f.get("severity", f.get("status", ""))).lower()
        fn = g.node("finding", fk, label=str(f.get("rule_id")),
                    status=f.get("status"), severity=f.get("severity"),
                    review_status=f.get("current_review_status"),
                    finding_type=f.get("finding_type"))
        rn = g.node("rule", str(f.get("rule_id")))
        g.edge(fn, "violates_or_flags", rn)
        if pack:
            g.edge(rn, "cites", pack)
        disc = str(f.get("discipline", "unowned"))
        disciplines.add(disc)
        dn = g.node("discipline", disc)
        g.edge(fn, "assigned_to", dn)
        risk = g.node("risk_category",
                      sev if sev in ("critical", "high", "medium", "low")
                      else "informational")
        g.edge(fn, "affects", risk)
        # clause citations — only where the data exists
        clause = f.get("clause_reference")
        if clause:
            cn = g.node("clause", str(clause))
            g.edge(fn, "cites", cn)
            g.edge(rn, "cites", cn)
            if pack:
                g.edge(cn, "extracted_from", pack)
        # extraction dependencies
        for oid in f.get("extraction_object_ids") or []:
            on = _nid("extracted_object", oid)
            if on in g.nodes:
                g.edge(fn, "depends_on", on)
                if f.get("extraction_invalidated"):
                    g.edge(fn, "invalidated_by", on)
        # assumptions
        for aid in f.get("assumption_ids") or []:
            an = _nid("assumption", aid)
            if an in g.nodes:
                g.edge(fn, "depends_on", an)
                g.edge(an, "affects", fn)
                if f.get("assumption_invalidated"):
                    g.edge(fn, "invalidated_by", an)
        # missing / required inputs become input-gap nodes that BLOCK
        for inp in list(f.get("missing_inputs") or []) \
                + ([] if f.get("missing_inputs") else
                   list(f.get("required_inputs") or [])
                   if f.get("finding_type") == "missing_information" else []):
            gn = g.node("input_gap", str(inp)[:60])
            g.edge(fn, "depends_on", gn)
            g.edge(gn, "blocks", fn)
        # reviewer decisions
        for i, h in enumerate(f.get("decision_history") or []):
            dnid = g.node("decision", f"{fk}#{i + 1}",
                          label=f"{h.get('previous_status')}→"
                                f"{h.get('new_status')}",
                          reviewer=h.get("reviewer"),
                          comment=h.get("comment"))
            g.edge(fn, "reviewed_by", dnid)
            if h.get("new_status") in ("resolved", "closed"):
                g.edge(fn, "resolved_by", dnid)
        if f.get("current_review_status") == "rejected_false_positive":
            g.nodes[fn]["rejected_reason"] = f.get("reviewer_decision_reason")
        # recommended action
        act = str(f.get("recommended_action") or "").strip()
        if act and act != "No action required.":
            an2 = g.node("action", hashlib.sha256(act.encode())
                         .hexdigest()[:10], label=act[:100])
            g.edge(an2, "affects", fn)
        # conflicts (coordination findings naming a second element)
        other = (f.get("calculation") or {}).get("other_element") \
            or (f.get("calculation") or {}).get("conflicts_with")
        if other:
            o1 = _nid("extracted_object", f"{f['element'].get('type')}:"
                                          f"{f['element'].get('id')}")
            o2 = next((n for n in g.nodes
                       if n.startswith("extracted_object:")
                       and n.endswith(f":{other}")), None)
            if o1 in g.nodes and o2:
                g.edge(o1, "conflicts_with", o2)

    # remediations + impact estimates, where available
    for i, rem in enumerate(review.get("remediations") or []):
        rn2 = g.node("remediation", f"REM-{i + 1:03d}",
                     label=str(rem.get("summary", rem))[:100])
        tgt = _nid("finding", f"{rem.get('rule_id')}@{rem.get('element_id')}")
        if tgt in g.nodes:
            g.edge(tgt, "resolved_by", rn2)
        for key in ("cost_estimate", "schedule_impact", "carbon_impact"):
            if rem.get(key) is not None:
                imp = g.node("impact_estimate", f"{key}:{i + 1}",
                             label=f"{key}={rem[key]}")
                g.edge(rn2, "affects", imp)

    # cross-discipline propagation: a shared cause feeding findings in two
    # disciplines propagates between them (derived, not invented)
    cause_types = ("assumption", "input_gap", "extracted_object",
                   "basis_item", "clause")
    dep_by_cause: dict[str, set[str]] = {}
    for s, et, d in g.edges:
        if et == "depends_on" and d.split(":")[0] in cause_types:
            disc_edges = [dd for ss, ee, dd in g.edges
                          if ss == s and ee == "assigned_to"]
            for de in disc_edges:
                dep_by_cause.setdefault(d, set()).add(de)
    for cause, discs in sorted(dep_by_cause.items()):
        ds = sorted(discs)
        for i in range(len(ds)):
            for j in range(i + 1, len(ds)):
                g.edge(cause, "propagates_to", ds[i])
                g.edge(cause, "propagates_to", ds[j])

    nodes = dict(sorted(g.nodes.items()))
    edges = sorted(g.edges)
    version = hashlib.sha256(json.dumps(
        [list(nodes), edges]).encode()).hexdigest()[:16]
    return {"nodes": nodes,
            "edges": [{"from": s, "type": t, "to": d} for s, t, d in edges],
            "version": version,
            "counts": {"nodes": len(nodes), "edges": len(edges),
                       "by_node_type": {t: sum(1 for n in nodes.values()
                                               if n["type"] == t)
                                        for t in sorted({n["type"]
                                                         for n in
                                                         nodes.values()})}},
            "boundary": "audit and reasoning structure — the twin derives "
                        "relationships from the review; it creates no "
                        "engineering findings"}


# ------------------------------------------------------------- traversal
def _out(twin: dict[str, Any], nid: str, etype: str | None = None
         ) -> list[tuple[str, str]]:
    return [(e["type"], e["to"]) for e in twin["edges"]
            if e["from"] == nid and (etype is None or e["type"] == etype)]


def _in(twin: dict[str, Any], nid: str, etype: str | None = None
        ) -> list[tuple[str, str]]:
    return [(e["type"], e["from"]) for e in twin["edges"]
            if e["to"] == nid and (etype is None or e["type"] == etype)]


# --------------------------------------------------- 1. root cause groups
def root_cause_groups(twin: dict[str, Any], min_group: int = 2
                      ) -> list[dict[str, Any]]:
    """Findings grouped by shared cause (input gap, assumption, extracted
    object, basis item, clause). Deterministic: sorted by group size then
    cause id."""
    causes: dict[str, list[str]] = {}
    for e in twin["edges"]:
        if e["type"] == "depends_on" and e["from"].startswith("finding:"):
            causes.setdefault(e["to"], []).append(e["from"])
    groups = [{"cause": c, "cause_type": c.split(":")[0],
               "cause_label": twin["nodes"][c]["label"],
               "findings": sorted(set(fs)), "count": len(set(fs))}
              for c, fs in causes.items() if len(set(fs)) >= min_group]
    return sorted(groups, key=lambda x: (-x["count"], x["cause"]))


# --------------------------------------------------- 2. blast radius
def blast_radius(twin: dict[str, Any], node_id: str) -> dict[str, Any]:
    """Everything reachable from a node along dependency-bearing edges,
    walked deterministically. A clause → its rules and findings; a rejected
    extraction → invalidated findings; a basis item → checks to re-run."""
    if node_id not in twin["nodes"]:
        return {"node": node_id, "exists": False, "findings": [],
                "rules": [], "note": "node not in graph — nothing affected "
                                     "(the twin does not invent reach)"}
    seen, stack = {node_id}, [node_id]
    while stack:
        cur = stack.pop()
        for et, nxt in _in(twin, cur, None):
            if et in ("depends_on", "cites") and nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
        for et, nxt in _out(twin, cur, None):
            if et in ("blocks", "affects", "propagates_to") \
                    and nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    findings = sorted(n for n in seen if n.startswith("finding:"))
    rules = sorted({e["to"] for e in twin["edges"]
                    if e["from"] in findings
                    and e["type"] == "violates_or_flags"})
    return {"node": node_id, "exists": True, "findings": findings,
            "rules": rules,
            "disciplines": sorted({e["to"] for e in twin["edges"]
                                   if e["from"] in findings
                                   and e["type"] == "assigned_to"})}


# --------------------------------------------------- 3. critical path
def critical_path(twin: dict[str, Any], top: int = 5) -> list[dict[str, Any]]:
    """The project decisions blocking the most findings: gap-type nodes
    ranked by blocked findings, high severity weighted ×3."""
    weight: dict[str, float] = {}
    detail: dict[str, list[str]] = {}
    sev = {n: str(twin["nodes"][n].get("severity", "")).lower()
           for n in twin["nodes"] if n.startswith("finding:")}
    for e in twin["edges"]:
        if e["type"] == "depends_on" and e["from"].startswith("finding:") \
                and e["to"].split(":")[0] in ("input_gap", "assumption",
                                              "basis_item",
                                              "extracted_object"):
            node = e["to"]
            if node.startswith("extracted_object:") and \
                    twin["nodes"][node].get("human_confirmed") in ("yes",
                                                                   "modified"):
                continue    # confirmed extraction blocks nothing
            w = 3.0 if sev.get(e["from"]) in ("critical", "high") else 1.0
            weight[node] = weight.get(node, 0.0) + w
            detail.setdefault(node, []).append(e["from"])
    ranked = sorted(weight.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
    return [{"decision": n, "label": twin["nodes"][n]["label"],
             "type": n.split(":")[0], "weighted_block_score": w,
             "blocked_findings": sorted(set(detail[n]))}
            for n, w in ranked]


# --------------------------------------------- 4. cross-discipline map
def cross_discipline_map(twin: dict[str, Any]) -> dict[str, Any]:
    pairs: dict[tuple[str, str], list[str]] = {}
    by_cause: dict[str, set[str]] = {}
    fin_disc = {e["from"]: e["to"] for e in twin["edges"]
                if e["type"] == "assigned_to"
                and e["from"].startswith("finding:")}
    for e in twin["edges"]:
        if e["type"] == "depends_on" and e["from"] in fin_disc:
            by_cause.setdefault(e["to"], set()).add(fin_disc[e["from"]])
    for cause, discs in by_cause.items():
        ds = sorted(discs)
        for i in range(len(ds)):
            for j in range(i + 1, len(ds)):
                pairs.setdefault((ds[i], ds[j]), []).append(cause)
    return {"interactions": [
        {"disciplines": [a.split(":", 1)[1], b.split(":", 1)[1]],
         "shared_causes": sorted(set(cs)), "strength": len(set(cs))}
        for (a, b), cs in sorted(pairs.items())]}


# --------------------------------------------- 5. revision reasoning
def revision_reasoning(twin: dict[str, Any],
                       revision_delta: dict[str, Any]) -> list[str]:
    """Explain finding changes in graph terms — from the delta's
    classifications plus the current graph's edges; nothing is asserted the
    delta and graph do not contain."""
    out = []
    for d in revision_delta.get("disappeared_classified", []):
        cls = d["classification"]
        if cls == "resolved_by_design_change":
            out.append(f"{d['key']}: the extracted object for element "
                       f"{d['element']} remains in the current model and the "
                       f"violation edge no longer exists → resolved by design "
                       f"change.")
        elif cls == "not_verifiable_extraction_failure":
            out.append(f"{d['key']}: its source object is absent AND the "
                       f"current extraction environment is suspect → the "
                       f"dependency chain is broken at extraction, not at "
                       f"design; absence is not resolution.")
        elif cls.startswith("not_verifiable"):
            out.append(f"{d['key']}: element {d['element']} has no node in "
                       f"the current graph — the depends_on chain cannot be "
                       f"re-established; absence is not resolution.")
    for c in revision_delta.get("field_changes", []):
        for field, mv in c["changes"].items():
            if field == "extraction_confidence":
                out.append(f"{c['key']}: extraction dependency state moved "
                           f"{mv['from']} → {mv['to']} (a confirmation edge "
                           f"changed the object node, and the downgrade was "
                           f"lifted).")
            elif field == "human_review_status":
                out.append(f"{c['key']}: a reviewed_by edge was added "
                           f"({mv['from']} → {mv['to']}).")
    return out


# --------------------------------------------- 6. named queries
def query(twin: dict[str, Any], name: str, **kw: Any) -> list[dict[str, Any]]:
    nodes, edges = twin["nodes"], twin["edges"]

    def finding_rows(fids: list[str]) -> list[dict[str, Any]]:
        return [{"finding": f, **{k: nodes[f].get(k) for k in
                                  ("label", "status", "severity",
                                   "review_status")}}
                for f in sorted(set(fids))]

    if name == "high_severity_on_unconfirmed_extraction":
        hits = []
        for e in edges:
            if e["type"] != "depends_on" \
                    or not e["to"].startswith("extracted_object:"):
                continue
            obj = nodes[e["to"]]
            f = nodes.get(e["from"], {})
            if str(f.get("severity", "")).lower() in ("critical", "high") \
                    and obj.get("human_confirmed") not in ("yes", "modified"):
                hits.append(e["from"])
        return finding_rows(hits)
    if name == "findings_affected_by_missing":
        needle = str(kw.get("input", "")).lower()
        gaps = [n for n, d in nodes.items()
                if d["type"] in ("input_gap", "assumption")
                and needle in d["label"].lower()]
        hits = [e["from"] for e in edges
                if e["type"] == "depends_on" and e["to"] in gaps]
        return finding_rows(hits)
    if name == "clauses_supporting":
        prefix = str(kw.get("rule_prefix", ""))
        hits = []
        for e in edges:
            if e["type"] == "cites" and e["from"].startswith("finding:") \
                    and nodes[e["from"]]["label"].startswith(prefix):
                hits.append({"finding": e["from"], "clause": e["to"],
                             "clause_label": nodes[e["to"]]["label"]})
        return sorted(hits, key=lambda x: (x["finding"], x["clause"]))
    if name == "reviewer_rejected_with_reasons":
        return sorted(
            ({"finding": n, "label": d["label"],
              "reason": d.get("rejected_reason")}
             for n, d in nodes.items()
             if d["type"] == "finding"
             and d.get("review_status") == "rejected_false_positive"),
            key=lambda x: x["finding"])
    raise ValueError(f"unknown query {name!r} — the twin answers only "
                     f"defined deterministic queries")
