"""v0.15 citation graph for RAG auditability."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from .rag_corpus import stable_hash
from .rag_grounding import build_finding_query
from .rag_index import HybridRagIndex


def build_citation_graph(results: dict[str, Any], chunks: list[dict[str, Any]], index: HybridRagIndex, *, max_findings: int = 80) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []

    def add_node(node_id: str, node_type: str, **attrs: Any) -> None:
        nodes.setdefault(node_id, {"id": node_id, "type": node_type, **attrs})

    for chunk in chunks:
        cid = chunk.get("chunk_id")
        if not cid:
            continue
        add_node(cid, "rag_chunk", title=chunk.get("title"), source_type=chunk.get("source_type"))
        rid = chunk.get("rule_id")
        cref = chunk.get("clause_reference")
        if rid:
            add_node(f"rule:{rid}", "rule", rule_id=rid)
            edges.append({"source": cid, "target": f"rule:{rid}", "type": "chunk_mentions_rule"})
        if cref:
            add_node(f"clause:{cref}", "clause", clause_reference=cref)
            edges.append({"source": cid, "target": f"clause:{cref}", "type": "chunk_cites_clause"})

    finding_count = 0
    for case_name, result in results.items():
        if case_name.startswith("_"):
            continue
        add_node(f"case:{case_name}", "design_case", case=case_name)
        for finding in result.get("findings", []):
            if finding_count >= max_findings:
                break
            finding_count += 1
            fid = f"finding:{case_name}:{finding.get('finding_id')}"
            add_node(fid, "finding", finding_id=finding.get("finding_id"), rule_id=finding.get("rule_id"), priority=finding.get("priority"))
            edges.append({"source": f"case:{case_name}", "target": fid, "type": "case_has_finding"})
            rule_id = finding.get("rule_id")
            clause = finding.get("clause_reference")
            if rule_id:
                add_node(f"rule:{rule_id}", "rule", rule_id=rule_id)
                edges.append({"source": fid, "target": f"rule:{rule_id}", "type": "finding_triggered_rule"})
            if clause:
                add_node(f"clause:{clause}", "clause", clause_reference=clause)
                edges.append({"source": fid, "target": f"clause:{clause}", "type": "finding_cites_clause"})
            hits = index.search(build_finding_query(finding), top_k=3)
            for rank, hit in enumerate(hits, start=1):
                chunk = hit.get("chunk", {})
                cid = chunk.get("chunk_id")
                if not cid:
                    continue
                edges.append({"source": fid, "target": cid, "type": "finding_supported_by_chunk", "rank": rank, "score": hit.get("score")})

    degree = Counter()
    for e in edges:
        degree[e["source"]] += 1
        degree[e["target"]] += 1
    orphan_findings = [n for n, attrs in nodes.items() if attrs.get("type") == "finding" and degree[n] <= 2]
    chunk_support = defaultdict(int)
    for e in edges:
        if e.get("type") == "finding_supported_by_chunk":
            chunk_support[e["target"]] += 1
    top_supporting_chunks = sorted(chunk_support.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    graph_hash = stable_hash({"nodes": sorted(nodes), "edges": edges}, 24)
    return {
        "graph_version": "v0.15-rag-citation-graph",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "finding_count": finding_count,
        "orphan_finding_count": len(orphan_findings),
        "top_supporting_chunks": [{"chunk_id": c, "support_count": n} for c, n in top_supporting_chunks],
        "graph_hash": graph_hash,
        "nodes": list(nodes.values()),
        "edges": edges,
    }


def summarize_citation_graph(graph: dict[str, Any]) -> dict[str, Any]:
    node_types = Counter(n.get("type") for n in graph.get("nodes", []))
    edge_types = Counter(e.get("type") for e in graph.get("edges", []))
    density = round(graph.get("edge_count", 0) / max(graph.get("node_count", 1), 1), 4)
    return {
        "summary_version": "v0.15-rag-citation-graph-summary",
        "node_type_counts": dict(sorted(node_types.items())),
        "edge_type_counts": dict(sorted(edge_types.items())),
        "edge_to_node_density": density,
        "orphan_finding_count": graph.get("orphan_finding_count", 0),
        "audit_status": "citation_graph_ready" if graph.get("orphan_finding_count", 1) == 0 and density >= 1.5 else "citation_graph_needs_review",
        "graph_hash": graph.get("graph_hash"),
    }
