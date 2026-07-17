"""Change-impact analysis between two review outputs."""

from __future__ import annotations

from typing import Any


def _key(f: dict[str, Any]) -> tuple[str, str, str]:
    elem = f.get("element") or {}
    return (str(f.get("rule_id")), str(elem.get("type")), str(elem.get("id")))


def compare_reviews(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    prev = {_key(f): f for f in previous.get("findings", [])}
    cur = {_key(f): f for f in current.get("findings", [])}
    introduced = [cur[k] for k in sorted(cur.keys() - prev.keys())]
    resolved = [prev[k] for k in sorted(prev.keys() - cur.keys())]
    persisted = []
    worsened = []
    improved = []
    for k in sorted(cur.keys() & prev.keys()):
        p, c = prev[k], cur[k]
        delta = float(c.get("risk_score", 0) or 0) - float(p.get("risk_score", 0) or 0)
        row = {"key": list(k), "previous_score": p.get("risk_score"), "current_score": c.get("risk_score"), "delta": round(delta, 1), "current": c}
        persisted.append(row)
        if delta >= 10:
            worsened.append(row)
        elif delta <= -10:
            improved.append(row)
    return {
        "introduced_count": len(introduced),
        "resolved_count": len(resolved),
        "persisted_count": len(persisted),
        "worsened_count": len(worsened),
        "improved_count": len(improved),
        "introduced": introduced,
        "resolved": resolved,
        "worsened": worsened,
        "improved": improved,
    }
