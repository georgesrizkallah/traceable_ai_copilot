"""AEC ontology and semantic normalization layer.

The prototype uses explicit JSON/BIM metadata, but real architecture models often
contain inconsistent labels: "office", "open office", "workspace", "class", etc.
This module simulates a small ontology layer that normalizes design labels before
compliance logic and records mapping confidence for auditability.
"""

from __future__ import annotations

from typing import Any

DEFAULT_ROOM_USE_ONTOLOGY: dict[str, dict[str, Any]] = {
    "office": {
        "canonical": "office",
        "synonyms": ["office", "private office", "open office", "workspace", "workroom"],
        "risk_note": "Business occupancy assumptions may apply depending on jurisdiction.",
    },
    "classroom": {
        "canonical": "classroom",
        "synonyms": ["class", "classroom", "teaching room", "learning studio", "studio classroom"],
        "risk_note": "Educational occupancy assumptions may apply.",
    },
    "assembly": {
        "canonical": "assembly",
        "synonyms": ["assembly", "auditorium", "lecture hall", "event hall", "multipurpose hall"],
        "risk_note": "Assembly spaces are high-impact for occupant load and egress.",
    },
    "retail": {
        "canonical": "retail",
        "synonyms": ["retail", "shop", "store", "showroom"],
        "risk_note": "Mercantile/retail assumptions may apply.",
    },
    "corridor": {
        "canonical": "corridor",
        "synonyms": ["corridor", "hall", "hallway", "circulation", "passage"],
        "risk_note": "Corridor width and dead-end constraints often apply.",
    },
    "storage": {
        "canonical": "storage",
        "synonyms": ["storage", "store", "archive", "closet", "back of house"],
        "risk_note": "Storage may carry different occupancy and fire-risk assumptions.",
    },
    "restroom": {
        "canonical": "restroom",
        "synonyms": ["restroom", "toilet", "wc", "bathroom", "lavatory"],
        "risk_note": "Accessibility and plumbing rules may apply in a future rulepack.",
    },
}


def _normalize(value: Any) -> str:
    return str(value or "").lower().strip().replace("_", " ").replace("-", " ")


def map_room_use(raw_use: Any, ontology: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    ontology = ontology or DEFAULT_ROOM_USE_ONTOLOGY
    raw = _normalize(raw_use)
    if not raw:
        return {"raw_use": raw_use, "canonical_use": "unknown", "confidence": 0.0, "mapping_method": "missing"}
    for canonical, entry in ontology.items():
        synonyms = [_normalize(s) for s in entry.get("synonyms", [])]
        if raw == canonical or raw in synonyms:
            return {
                "raw_use": raw_use,
                "canonical_use": entry.get("canonical", canonical),
                "confidence": 0.96,
                "mapping_method": "exact_synonym",
                "risk_note": entry.get("risk_note"),
            }
        if any(raw in s or s in raw for s in synonyms if len(s) >= 4):
            return {
                "raw_use": raw_use,
                "canonical_use": entry.get("canonical", canonical),
                "confidence": 0.72,
                "mapping_method": "partial_match",
                "risk_note": entry.get("risk_note"),
            }
    return {
        "raw_use": raw_use,
        "canonical_use": "unknown",
        "confidence": 0.25,
        "mapping_method": "unmapped",
        "risk_note": "Manual classification required before official compliance review.",
    }


def build_ontology_map(design: dict[str, Any], ontology: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for room in design.get("rooms", []):
        mapped = map_room_use(room.get("use"), ontology)
        rows.append({
            "room_id": room.get("id"),
            "room_name": room.get("name"),
            **mapped,
        })
    low_confidence = [r for r in rows if float(r.get("confidence", 0)) < 0.75]
    by_canonical: dict[str, int] = {}
    for row in rows:
        key = str(row.get("canonical_use", "unknown"))
        by_canonical[key] = by_canonical.get(key, 0) + 1
    return {
        "ontology_version": "demo-aec-room-use-ontology-v0.6",
        "mapped_room_count": len(rows),
        "low_confidence_count": len(low_confidence),
        "by_canonical_use": by_canonical,
        "mappings": rows,
        "recommendation": "Use this layer before rule selection so code profiles can reason over normalized uses instead of inconsistent BIM labels.",
    }
