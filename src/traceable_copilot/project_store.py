"""Project persistence — the scalability backbone.

A focused SQLite store that groups drawing reviews into projects, keeps a review
history, and aggregates portfolio-level risk. This is what turns the tool from a
one-file checker into something that tracks a project (or a whole portfolio of
projects) over time — the shape a commercial design-review product needs.

Dependency-free (stdlib ``sqlite3``), single-file database, safe for concurrent
readers, and trivially replaceable by Postgres behind the same method surface
when the product scales to multi-tenant cloud.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 1


class ProjectStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reviews (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    drawing_name TEXT NOT NULL,
                    ingestion_format TEXT,
                    fail INTEGER, warning INTEGER, info INTEGER,
                    max_risk REAL, total_risk REAL, finding_count INTEGER,
                    summary_json TEXT, result_json TEXT,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id)
                );
                CREATE INDEX IF NOT EXISTS idx_reviews_project ON reviews(project_id, created_at);
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )

    # ---- projects ----------------------------------------------------------
    def create_project(self, name: str) -> str:
        pid = uuid.uuid4().hex[:12]
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO projects(id, name, created_at) VALUES (?, ?, ?)",
                (pid, name, time.time()),
            )
        return pid

    def get_or_create_project(self, name: str) -> str:
        with self._conn() as conn:
            row = conn.execute("SELECT id FROM projects WHERE name = ?", (name,)).fetchone()
            if row:
                return row["id"]
        return self.create_project(name)

    def list_projects(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
        return [self._project_summary(dict(r)) for r in rows]

    # ---- reviews -----------------------------------------------------------
    def add_review(self, project_id: str, result: dict[str, Any]) -> str:
        rid = uuid.uuid4().hex[:12]
        summary = result.get("summary", {})
        ingestion = result.get("ingestion", {})
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO reviews(
                    id, project_id, drawing_name, ingestion_format,
                    fail, warning, info, max_risk, total_risk, finding_count,
                    summary_json, result_json, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rid, project_id,
                    result.get("project", {}).get("name", "drawing"),
                    ingestion.get("format"),
                    int(summary.get("fail", 0)), int(summary.get("warning", 0)),
                    int(summary.get("info", 0)),
                    float(summary.get("max_risk_score", 0) or 0),
                    float(summary.get("total_risk_score", 0) or 0),
                    int(summary.get("finding_count", 0)),
                    json.dumps(summary),
                    json.dumps(_slim_result(result)),
                    time.time(),
                ),
            )
        return rid

    def list_reviews(self, project_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, drawing_name, ingestion_format, fail, warning, info, "
                "max_risk, total_risk, finding_count, created_at "
                "FROM reviews WHERE project_id = ? ORDER BY created_at DESC",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_review(self, review_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT result_json FROM reviews WHERE id = ?", (review_id,)).fetchone()
        return json.loads(row["result_json"]) if row else None

    # ---- aggregation -------------------------------------------------------
    def _project_summary(self, project: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn:
            agg = conn.execute(
                """SELECT COUNT(*) n, COALESCE(SUM(fail),0) fail, COALESCE(SUM(warning),0) warn,
                          COALESCE(MAX(max_risk),0) max_risk, COALESCE(SUM(total_risk),0) total_risk
                   FROM reviews WHERE project_id = ?""",
                (project["id"],),
            ).fetchone()
        return {
            "id": project["id"],
            "name": project["name"],
            "created_at": project["created_at"],
            "review_count": agg["n"],
            "open_failures": agg["fail"],
            "open_warnings": agg["warn"],
            "max_risk": round(agg["max_risk"], 1),
            "portfolio_risk": round(agg["total_risk"], 1),
        }

    def portfolio(self) -> dict[str, Any]:
        projects = self.list_projects()
        return {
            "project_count": len(projects),
            "total_reviews": sum(p["review_count"] for p in projects),
            "total_open_failures": sum(p["open_failures"] for p in projects),
            "portfolio_risk": round(sum(p["portfolio_risk"] for p in projects), 1),
            "projects": projects,
        }


def _slim_result(result: dict[str, Any]) -> dict[str, Any]:
    """Persist a compact copy: drop the bulky design echo, keep findings + meta."""
    slim = dict(result)
    design = slim.get("design", {})
    slim["design"] = {
        "project": design.get("project", {}),
        "rooms": design.get("rooms", []),
        "doors": design.get("doors", []),
        "exits": design.get("exits", []),
    }
    return slim
