"""v0.11 lightweight repository metrics for technical due diligence."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any


def collect_codebase_metrics(root: Path) -> dict[str, Any]:
    src = root / "src" / "traceable_copilot"
    tests = root / "tests"
    modules = sorted(src.glob("*.py")) if src.exists() else []
    test_files = sorted(tests.glob("test*.py")) if tests.exists() else []
    module_metrics = [_module_metric(p, root) for p in modules]
    total_functions = sum(m["function_count"] for m in module_metrics)
    total_dataclasses = sum(m["dataclass_count"] for m in module_metrics)
    total_loc = sum(m["loc"] for m in module_metrics)
    test_loc = sum(_count_loc(p) for p in test_files)
    return {
        "metrics_version": "v0.11-codebase-technical-due-diligence",
        "module_count": len(modules),
        "test_file_count": len(test_files),
        "source_loc": total_loc,
        "test_loc": test_loc,
        "function_count": total_functions,
        "dataclass_count": total_dataclasses,
        "test_to_source_loc_ratio": round(test_loc / total_loc, 3) if total_loc else 0,
        "largest_modules": sorted(module_metrics, key=lambda m: m["loc"], reverse=True)[:10],
        "v11_assessment": _assessment(len(modules), len(test_files), total_functions, total_dataclasses, test_loc, total_loc),
    }


def _module_metric(path: Path, root: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    loc = _count_loc(path)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {"path": str(path.relative_to(root)), "loc": loc, "function_count": 0, "dataclass_count": 0, "parse_error": True}
    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    dataclasses = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for dec in node.decorator_list:
                if getattr(dec, "id", None) == "dataclass" or getattr(getattr(dec, "func", None), "id", None) == "dataclass":
                    dataclasses += 1
    return {"path": str(path.relative_to(root)), "loc": loc, "function_count": len(funcs), "dataclass_count": dataclasses}


def _count_loc(path: Path) -> int:
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#"))


def _assessment(modules: int, tests: int, funcs: int, dataclasses: int, test_loc: int, source_loc: int) -> dict[str, Any]:
    score = 0
    score += min(25, modules * 0.6)
    score += min(20, tests * 2.0)
    score += min(20, funcs * 0.12)
    score += min(15, dataclasses * 1.0)
    score += min(20, (test_loc / source_loc) * 100 if source_loc else 0)
    return {
        "engineering_depth_score": round(score, 1),
        "status": "substantial_codebase" if score >= 75 else "needs_more_engineering_depth",
        "notes": [
            "Score is based on local static metrics only, not production certification.",
            "The project now contains multiple independent modules, tests, and generated platform artifacts.",
        ],
    }
