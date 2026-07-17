"""Reproducibility and release bill-of-materials utilities."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_release_reproducibility_manifest(root: Path, max_files: int = 500) -> dict[str, Any]:
    included = []
    ignored_parts = {"__pycache__", ".git", ".pytest_cache"}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in ignored_parts for part in path.parts):
            continue
        rel = path.relative_to(root).as_posix()
        if rel.endswith(".zip") or rel.endswith(".sqlite") or rel.endswith(".pyc"):
            continue
        included.append({"path": rel, "bytes": path.stat().st_size, "sha256": file_sha256(path)})
        if len(included) >= max_files:
            break
    aggregate = hashlib.sha256(json.dumps(included, sort_keys=True).encode("utf-8")).hexdigest()
    by_ext: dict[str, int] = {}
    for item in included:
        ext = Path(item["path"]).suffix or "[no_ext]"
        by_ext[ext] = by_ext.get(ext, 0) + 1
    return {
        "manifest_version": "v0.13-reproducible-release-bom",
        "file_count": len(included),
        "aggregate_manifest_sha256": aggregate,
        "files_by_extension": dict(sorted(by_ext.items())),
        "files": included,
        "reproducibility_commands": [
            "python run_demo.py",
            "python -m unittest discover -s tests",
            "python -m src.traceable_copilot.cli --cases-dir data/cases --rules data/rules.json --clauses data/clause_bank.json --occupancy-profile data/occupancy_profiles.json --expected data/benchmark_expected.json --out-dir outputs",
        ],
    }
