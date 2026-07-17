"""v0.16 evidence lattice for RAG-backed compliance review.

A graph says what is connected; an evidence lattice also records support levels,
source hashes, and whether a finding is decision-grade, explanation-grade, or
needs professional review.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .rag_corpus import stable_hash


def _iter_results(results: dict[str, Any]):
    for case_name, result in results.items():
        if case_name.startswith("_"):
            continue
        yield case_name, result


def build_evidence_lattice(results: dict[str, Any], retrieval_traces: dict[str, Any]) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    trace_by_finding = {t.get("finding_id"): t for t in retrieval_traces.get("traces", []) if t.get("finding_id")}

    def add_node(node_id: str, node_type: str, **attrs: Any) -> None:
        nodes[node_id] = {"id": node_id, "type": node_type, **attrs}

    def add_edge(src: str, dst: str, edge_type: str, **attrs: Any) -> None:
        edges.append({"source": src, "target": dst, "type": edge_type, **attrs})

    for case_name, result in _iter_results(results):
        case_id = f"case:{case_name}"
        add_node(case_id, "design_case", case_name=case_name, project=result.get("project", {}))
        for f in result.get("findings", []):
            fid = f"finding:{f.get('finding_id')}"
            add_node(fid, "finding", finding_id=f.get("finding_id"), rule_id=f.get("rule_id"), priority=f.get("priority"), risk_score=f.get("risk_score"), evidence_hash=f.get("evidence_hash"))
            add_edge(case_id, fid, "contains_finding")
            elem = f.get("element", {}) or {}
            elem_id = f"element:{elem.get('type')}:{elem.get('id')}"
            add_node(elem_id, "model_element", element_type=elem.get("type"), element_id=elem.get("id"))
            add_edge(fid, elem_id, "about_element")
            rule_id = f"rule:{f.get('rule_id')}"
            add_node(rule_id, "rule", rule_id=f.get("rule_id"), rule_name=f.get("rule_name"), clause_reference=f.get("clause_reference"))
            add_edge(fid, rule_id, "checked_by_rule")
            cref = f.get("clause_reference")
            if cref:
                clause_id = f"clause:{cref}"
                add_node(clause_id, "clause", clause_reference=cref)
                add_edge(rule_id, clause_id, "cites_clause")
            trace = trace_by_finding.get(f.get("finding_id"), {})
            hits = trace.get("hits", [])
            for rank, hit in enumerate(hits, start=1):
                chunk = hit.get("chunk", {})
                chunk_id = f"chunk:{chunk.get('chunk_id')}"
                add_node(chunk_id, "rag_chunk", chunk_id=chunk.get("chunk_id"), source_type=chunk.get("source_type"), source_hash=stable_hash(chunk, 16))
                add_edge(fid, chunk_id, "supported_by_chunk", rank=rank, score=hit.get("score"), citation_contract_score=hit.get("citation_contract_score"))
                if chunk.get("clause_reference"):
                    add_edge(chunk_id, f"clause:{chunk.get('clause_reference')}", "derived_from_clause")
                if chunk.get("rule_id"):
                    add_edge(chunk_id, f"rule:{chunk.get('rule_id')}", "derived_from_rule")

    metrics = _lattice_metrics(nodes, edges)
    return {
        "lattice_version": "v0.16-evidence-lattice",
        "nodes": list(nodes.values()),
        "edges": edges,
        "metrics": metrics,
        "lattice_hash": stable_hash({"nodes": nodes, "edges": edges}, 20),
    }


def _lattice_metrics(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    by_type = defaultdict(int)
    for n in nodes.values():
        by_type[n.get("type", "unknown")] += 1
    finding_ids = [n["id"] for n in nodes.values() if n.get("type") == "finding"]
    support_counts = defaultdict(int)
    for e in edges:
        if e.get("type") == "supported_by_chunk":
            support_counts[e["source"]] += 1
    supported_findings = sum(1 for fid in finding_ids if support_counts.get(fid, 0) > 0)
    dense_support = sum(1 for fid in finding_ids if support_counts.get(fid, 0) >= 3)
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "node_type_counts": dict(sorted(by_type.items())),
        "finding_count": len(finding_ids),
        "supported_finding_count": supported_findings,
        "dense_support_finding_count": dense_support,
        "support_coverage": round(supported_findings / max(len(finding_ids), 1), 4),
        "dense_support_ratio": round(dense_support / max(len(finding_ids), 1), 4),
        "audit_readiness": "frontier_grade" if supported_findings == len(finding_ids) and dense_support >= int(0.7 * max(len(finding_ids), 1)) else "needs_more_support_density",
    }
