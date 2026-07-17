"""v0.12 persistent review/event store.

This module intentionally uses only the Python standard library so the prototype can
prove persistence, event logging, and migration logic without external services.
It is a local stand-in for a future PostgreSQL/Supabase/Aurora deployment.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .review_cache import stable_hash

SCHEMA_VERSION = 3


@dataclass(frozen=True)
class ReviewRecord:
    review_key: str
    project_name: str
    summary: dict[str, Any]
    finding_count: int
    payload_hash: str


class SQLiteReviewStore:
    """Small SQLite-backed system-of-record for review outputs and events."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def connection(self):
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def initialize(self) -> list[dict[str, Any]]:
        """Apply idempotent migrations and return a migration log."""
        migrations: list[dict[str, Any]] = []
        with self.connection() as conn:
            current = _schema_version(conn)
            if current < 1:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS reviews (
                        review_key TEXT PRIMARY KEY,
                        project_name TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        payload_hash TEXT NOT NULL,
                        finding_count INTEGER NOT NULL,
                        fail_count INTEGER NOT NULL,
                        warning_count INTEGER NOT NULL,
                        info_count INTEGER NOT NULL,
                        total_risk_score REAL NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                _set_schema_version(conn, 1)
                migrations.append({"from": current, "to": 1, "name": "create_reviews"})
                current = 1
            if current < 2:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS review_events (
                        event_id TEXT PRIMARY KEY,
                        review_key TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        event_json TEXT NOT NULL,
                        event_hash TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY(review_key) REFERENCES reviews(review_key)
                    )
                    """
                )
                _set_schema_version(conn, 2)
                migrations.append({"from": current, "to": 2, "name": "create_review_events"})
                current = 2
            if current < 3:
                conn.execute("CREATE INDEX IF NOT EXISTS idx_reviews_project ON reviews(project_name)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_events_review ON review_events(review_key)")
                _set_schema_version(conn, 3)
                migrations.append({"from": current, "to": 3, "name": "add_query_indexes"})
        return migrations

    def upsert_review(self, review_key: str, result: dict[str, Any]) -> ReviewRecord:
        payload_json = json.dumps(result, sort_keys=True, ensure_ascii=False)
        payload_hash = stable_hash(result)
        summary = result.get("summary", {}) or {}
        project_name = str(result.get("project", {}).get("name") or result.get("project", {}).get("building_type") or "unknown")
        findings = result.get("findings", []) or []
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO reviews(review_key, project_name, payload_json, payload_hash, finding_count,
                                    fail_count, warning_count, info_count, total_risk_score)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(review_key) DO UPDATE SET
                    project_name=excluded.project_name,
                    payload_json=excluded.payload_json,
                    payload_hash=excluded.payload_hash,
                    finding_count=excluded.finding_count,
                    fail_count=excluded.fail_count,
                    warning_count=excluded.warning_count,
                    info_count=excluded.info_count,
                    total_risk_score=excluded.total_risk_score
                """,
                (
                    review_key,
                    project_name,
                    payload_json,
                    payload_hash,
                    len(findings),
                    int(summary.get("fail", 0) or 0),
                    int(summary.get("warning", 0) or 0),
                    int(summary.get("info", 0) or 0),
                    float(summary.get("total_risk_score", 0) or 0),
                ),
            )
        return ReviewRecord(review_key, project_name, summary, len(findings), payload_hash)

    def append_event(self, review_key: str, event_type: str, event: dict[str, Any]) -> str:
        event_payload = {"review_key": review_key, "event_type": event_type, "event": event}
        event_hash = stable_hash(event_payload)
        event_id = event_hash[:24]
        with self.connection() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO review_events(event_id, review_key, event_type, event_json, event_hash)
                VALUES(?, ?, ?, ?, ?)
                """,
                (event_id, review_key, event_type, json.dumps(event, sort_keys=True, ensure_ascii=False), event_hash),
            )
        return event_id

    def get_review(self, review_key: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute("SELECT payload_json FROM reviews WHERE review_key=?", (review_key,)).fetchone()
        if not row:
            return None
        return json.loads(row["payload_json"])

    def list_reviews(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT review_key, project_name, payload_hash, finding_count, fail_count, warning_count,
                       info_count, total_risk_score, created_at
                FROM reviews ORDER BY review_key
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def list_events(self, review_key: str | None = None) -> list[dict[str, Any]]:
        with self.connection() as conn:
            if review_key:
                rows = conn.execute(
                    "SELECT event_id, review_key, event_type, event_hash, created_at FROM review_events WHERE review_key=? ORDER BY created_at, event_id",
                    (review_key,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT event_id, review_key, event_type, event_hash, created_at FROM review_events ORDER BY created_at, event_id"
                ).fetchall()
        return [dict(row) for row in rows]


def _schema_version(conn: sqlite3.Connection) -> int:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER NOT NULL)")
    row = conn.execute("SELECT MAX(version) AS version FROM schema_migrations").fetchone()
    return int(row["version"] or 0) if row else 0


def _set_schema_version(conn: sqlite3.Connection, version: int) -> None:
    conn.execute("INSERT INTO schema_migrations(version) VALUES(?)", (version,))


def build_sqlite_persistence_audit(results: dict[str, Any], db_path: str | Path) -> dict[str, Any]:
    store = SQLiteReviewStore(db_path)
    migrations = store.initialize()
    written = []
    for name, result in sorted(results.items()):
        if name.startswith("_"):
            continue
        record = store.upsert_review(name, result)
        store.append_event(name, "review.created_or_updated", {"payload_hash": record.payload_hash})
        for finding in result.get("findings", [])[:5]:
            store.append_event(
                name,
                "finding.indexed",
                {
                    "finding_id": finding.get("finding_id"),
                    "rule_id": finding.get("rule_id"),
                    "priority": finding.get("priority"),
                    "evidence_hash": finding.get("evidence_hash"),
                },
            )
        written.append({"review_key": record.review_key, "payload_hash": record.payload_hash, "finding_count": record.finding_count})
    listed = store.list_reviews()
    events = store.list_events()
    roundtrip_ok = all(store.get_review(item["review_key"]) is not None for item in listed)
    return {
        "artifact": "sqlite_persistence_audit_v12",
        "schema_version": SCHEMA_VERSION,
        "db_path": str(db_path),
        "migration_count": len(migrations),
        "migrations_applied": migrations,
        "reviews_written": len(written),
        "events_written": len(events),
        "roundtrip_ok": roundtrip_ok,
        "index_coverage": {
            "reviews_indexed": len(listed),
            "reviews_with_hash": sum(1 for row in listed if row.get("payload_hash")),
            "events_with_hash": sum(1 for row in events if row.get("event_hash")),
        },
        "sample_reviews": listed[:5],
        "status": "persistent_store_ready" if roundtrip_ok and len(listed) > 0 else "store_needs_attention",
    }
