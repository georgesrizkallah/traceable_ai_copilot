"""Compliance knowledge graph construction for CodeTrace AI v0.7.

This module turns a review portfolio into a graph-shaped audit representation.
It is intentionally dependency-free so it can run in the prototype without a graph DB.
A production system could persist the same objects into Neo4j, RDF, or a property graph.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


def _node(node_id: str, label: str, **properties: Any) -> dict[str, Any]:
    return {"id": node_id, "label": label, "properties": {k: v for k, v in properties.items() if v is not None}}


def _edge(src: str, rel: str, dst: str, **properties: Any) -> dict[str, Any]:
    return {"source": src, "relationship": rel, "target": dst, "properties": {k: v for k, v in properties.items() if v is not None}}


def build_compliance_knowledge_graph(results: dict[str, Any], clauses: list[dict[str, Any]] | dict[str, Any]) -> dict[str, Any]:
    """Build a graph of projects, elements, findings, rules, clauses, and evidence.

    The graph makes traceability inspectable: a reviewer can see exactly which
    project element triggered which finding, which rule generated it, and which
    clause evidence was attached.
    """
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    rule_counter: Counter[str] = Counter()
    clause_counter: Counter[str] = Counter()
    priority_counter: Counter[str] = Counter()
    project_risk: dict[str, float] = {}

    clause_items = clauses.get("clauses", clauses) if isinstance(clauses, dict) else clauses
    for clause in clause_items or []:
        ref = str(clause.get("reference") or clause.get("clause_reference") or clause.get("id") or "unknown")
        cid = f"clause:{ref}"
        nodes[cid] = _node(cid, "Clause", reference=ref, title=clause.get("title"), source_note=clause.get("source_note"))

    for case_name, review in results.items():
        if case_name.startswith("_") or not isinstance(review, dict):
            continue
        project = review.get("project", {})
        project_id = f"project:{case_name}"
        summary = review.get("summary", {})
        project_risk[case_name] = float(summary.get("total_risk_score", 0) or 0)
        nodes[project_id] = _node(
            project_id,
            "Project",
            file=case_name,
            name=project.get("name"),
            building_type=project.get("building_type"),
            jurisdiction=project.get("jurisdiction"),
            design_stage=project.get("design_stage"),
            total_risk_score=summary.get("total_risk_score", 0),
            max_risk_score=summary.get("max_risk_score", 0),
        )

        for finding in review.get("findings", []):
            fid = f"finding:{case_name}:{finding.get('finding_id')}"
            rule_id = str(finding.get("rule_id") or "unknown")
            rid = f"rule:{rule_id}"
            elem = finding.get("element", {}) or {}
            elem_id = f"element:{case_name}:{elem.get('type','unknown')}:{elem.get('id','unknown')}"
            clause_ref = str(finding.get("clause_reference") or "unknown")
            clause_id = f"clause:{clause_ref}"
            evidence_id = f"evidence:{case_name}:{finding.get('evidence_hash','missing')}"

            rule_counter[rule_id] += 1
            clause_counter[clause_ref] += 1
            priority_counter[str(finding.get("priority", "P4"))] += 1

            nodes[rid] = _node(rid, "Rule", rule_id=rule_id, name=finding.get("rule_name"), check_type=finding.get("check_type"))
            nodes[elem_id] = _node(elem_id, "DesignElement", element_type=elem.get("type"), element_id=elem.get("id"), project_file=case_name)
            nodes[fid] = _node(
                fid,
                "Finding",
                finding_id=finding.get("finding_id"),
                status=finding.get("status"),
                priority=finding.get("priority"),
                risk_score=finding.get("risk_score"),
                confidence=finding.get("confidence"),
                message=finding.get("message"),
            )
            nodes[evidence_id] = _node(evidence_id, "Evidence", evidence_hash=finding.get("evidence_hash"), measured_value=finding.get("measured_value"), required_value=finding.get("required_value"), unit=finding.get("unit"))
            if clause_id not in nodes:
                nodes[clause_id] = _node(clause_id, "Clause", reference=clause_ref, title="Referenced by finding but not found in clause bank")

            edges.append(_edge(project_id, "HAS_FINDING", fid))
            edges.append(_edge(fid, "ABOUT_ELEMENT", elem_id))
            edges.append(_edge(fid, "EVALUATED_BY", rid))
            edges.append(_edge(fid, "SUPPORTED_BY", evidence_id))
            edges.append(_edge(rid, "CITES", clause_id))
            edges.append(_edge(fid, "CITES", clause_id))

    high_risk_paths = []
    for edge in edges:
        if edge["relationship"] != "HAS_FINDING":
            continue
        fnode = nodes.get(edge["target"], {})
        props = fnode.get("properties", {})
        if props.get("priority") == "P1":
            high_risk_paths.append({
                "project": edge["source"],
                "finding": edge["target"],
                "risk_score": props.get("risk_score"),
                "message": props.get("message"),
            })

    cypher_like = [
        "// Example graph seed syntax for a future Neo4j/proper graph implementation",
        "// MERGE (p:Project {id: $project_id})-[:HAS_FINDING]->(f:Finding {id: $finding_id})",
        "// MERGE (f)-[:EVALUATED_BY]->(r:Rule {rule_id: $rule_id})",
        "// MERGE (r)-[:CITES]->(c:Clause {reference: $clause_reference})",
    ]

    connected_findings = sum(1 for e in edges if e["relationship"] == "SUPPORTED_BY")
    finding_count = sum(1 for n in nodes.values() if n["label"] == "Finding")
    trace_density = round(connected_findings / finding_count, 3) if finding_count else 1.0

    return {
        "graph_version": "codetrace-knowledge-graph-v0.7",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "trace_density": trace_density,
        "labels": dict(Counter(n["label"] for n in nodes.values())),
        "relationships": dict(Counter(e["relationship"] for e in edges)),
        "top_rules_by_finding_count": rule_counter.most_common(10),
        "top_clauses_by_finding_count": clause_counter.most_common(10),
        "priority_distribution": dict(priority_counter),
        "project_risk_ranking": sorted(project_risk.items(), key=lambda x: x[1], reverse=True),
        "high_risk_trace_paths": high_risk_paths[:25],
        "nodes": list(nodes.values()),
        "edges": edges,
        "cypher_like_seed": cypher_like,
    }
