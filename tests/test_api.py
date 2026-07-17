"""REST API smoke tests (skipped if FastAPI/test deps are unavailable)."""
from __future__ import annotations

from pathlib import Path
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("multipart")
from fastapi.testclient import TestClient  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DXF = ROOT / "data" / "drawings" / "shop_drawing_demo.dxf"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CODETRACE_DB", str(tmp_path / "api.db"))
    import importlib
    import api_fastapi
    importlib.reload(api_fastapi)
    return TestClient(api_fastapi.app)


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert ".dxf" in body["supported_filetypes"]


@pytest.mark.skipif(not DXF.exists(), reason="DXF fixture missing")
def test_review_upload_and_portfolio(client):
    with open(DXF, "rb") as fh:
        r = client.post("/review", files={"file": ("shop.dxf", fh, "application/octet-stream")},
                        data={"project": "Tower A"})
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["fail"] >= 1
    assert body["review_id"]
    assert any(p["name"] == "Tower A" for p in client.get("/projects").json())
    assert client.get("/portfolio").json()["total_open_failures"] >= 1
