"""REST API for CodeTrace AI — the commercial/cloud surface.

A clean FastAPI service over the same engine the desktop app uses:

    POST   /review                 multipart drawing upload -> traceable findings
    POST   /projects               create a project
    GET    /projects               list projects (with rolled-up risk)
    GET    /projects/{id}/reviews  reviews recorded under a project
    GET    /reviews/{id}           full stored review result
    GET    /portfolio              portfolio-level risk across all projects
    GET    /health                 liveness + capability flags

This is the same logic exposed to the GUI, so behaviour is identical across the
desktop app, the CLI, and the API. Swapping the SQLite ProjectStore for Postgres
behind the same methods is the path to multi-tenant cloud.

Run:  uvicorn api_fastapi:app --reload
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

try:
    from fastapi import FastAPI, File, Form, HTTPException, UploadFile
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("Install FastAPI with `pip install fastapi uvicorn`.") from exc

from src.traceable_copilot.engine_service import format_supported_filetypes, review_drawing
from src.traceable_copilot.project_store import ProjectStore
from src.traceable_copilot.review_diff import diff_latest_reviews, diff_reviews

app = FastAPI(title="CodeTrace AI", version="0.14.0",
              description="Traceable, multimodal building-code compliance review.")

STORE = ProjectStore(os.environ.get("CODETRACE_DB", str(Path.home() / "CodeTraceAI" / "api.db")))


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": app.version,
        "supported_filetypes": format_supported_filetypes(),
        "ai_backends_enabled": bool(os.environ.get("ANTHROPIC_API_KEY")),
    }


@app.post("/review")
async def review(
    file: UploadFile = File(...),
    project: str | None = Form(default=None),
    scale_m_per_unit: float | None = Form(default=None),
    page_number: int = Form(default=1),
    explainer_backend: str = Form(default="deterministic"),
    use_vision: bool = Form(default=True),
) -> dict[str, Any]:
    suffix = Path(file.filename or "upload").suffix or ".bin"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name
    try:
        result = review_drawing(
            tmp_path, scale_m_per_unit=scale_m_per_unit, page_number=page_number,
            explainer_backend=explainer_backend, use_vision=use_vision,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"{type(exc).__name__}: {exc}") from exc
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    review_id = None
    if project:
        pid = STORE.get_or_create_project(project)
        review_id = STORE.add_review(pid, result)
    return {
        "review_id": review_id,
        "project": result.get("project", {}),
        "ingestion": result.get("ingestion", {}),
        "summary": result.get("summary", {}),
        "findings": result.get("findings", []),
    }


@app.post("/projects")
def create_project(name: str = Form(...)) -> dict[str, Any]:
    return {"id": STORE.create_project(name), "name": name}


@app.get("/projects")
def list_projects() -> list[dict[str, Any]]:
    return STORE.list_projects()


@app.get("/projects/{project_id}/reviews")
def project_reviews(project_id: str) -> list[dict[str, Any]]:
    return STORE.list_reviews(project_id)


@app.get("/reviews/{review_id}")
def get_review(review_id: str) -> dict[str, Any]:
    result = STORE.get_review(review_id)
    if result is None:
        raise HTTPException(status_code=404, detail="review not found")
    return result


@app.get("/portfolio")
def portfolio() -> dict[str, Any]:
    return STORE.portfolio()


@app.get("/projects/{project_id}/diff")
def project_latest_diff(project_id: str) -> dict[str, Any]:
    """Diff the two most recent revisions reviewed under a project."""
    diff = diff_latest_reviews(STORE, project_id)
    if diff is None:
        raise HTTPException(status_code=409, detail="project needs at least two reviews to diff")
    return diff


@app.get("/diff")
def diff_two_reviews(old_review_id: str, new_review_id: str) -> dict[str, Any]:
    """Diff two specific stored reviews (e.g. revision A vs revision B)."""
    old = STORE.get_review(old_review_id)
    new = STORE.get_review(new_review_id)
    if old is None or new is None:
        raise HTTPException(status_code=404, detail="one or both reviews not found")
    return diff_reviews(old, new)
