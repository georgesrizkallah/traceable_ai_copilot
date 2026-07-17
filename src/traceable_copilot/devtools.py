"""Developer-facing v0.11 command tools.

Examples:
    python -m src.traceable_copilot.devtools contract-audit --outputs outputs
    python -m src.traceable_copilot.devtools trace-query --outputs outputs --query "priority=P1"
    python -m src.traceable_copilot.devtools snapshots --outputs outputs
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .golden_snapshots import build_golden_snapshot_manifest
from .loader import load_json, save_json
from .review_cache import build_review_cache_index
from .schema_contract import audit_result_contract, build_openapi_contract
from .trace_query import query_findings


def load_review_results(outputs_dir: str | Path) -> dict[str, Any]:
    """Load review result JSON files from an outputs directory."""
    out = Path(outputs_dir)
    results: dict[str, Any] = {}
    for path in sorted(out.glob("case_*_report.json")):
        # Ignore revised cases by default because benchmark case keys map to original inputs.
        if "revision" in path.stem:
            continue
        case_name = path.name.replace("_report.json", ".json")
        results[case_name] = load_json(path)
    return results


def emit(data: Any, output: str | None) -> None:
    if output:
        save_json(data, output)
    else:
        print(json.dumps(data, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="CodeTrace AI v0.11 developer tools")
    sub = parser.add_subparsers(dest="command", required=True)

    contract = sub.add_parser("contract-audit", help="Audit generated review JSON against the v0.11 response contract")
    contract.add_argument("--outputs", default="outputs")
    contract.add_argument("--out")

    trace = sub.add_parser("trace-query", help="Query generated findings with the safe trace-query language")
    trace.add_argument("--outputs", default="outputs")
    trace.add_argument("--query", required=True)
    trace.add_argument("--limit", type=int, default=50)
    trace.add_argument("--out")

    snapshots = sub.add_parser("snapshots", help="Build golden regression snapshots from generated review JSON")
    snapshots.add_argument("--outputs", default="outputs")
    snapshots.add_argument("--out")

    cache = sub.add_parser("cache-index", help="Build a content-addressed cache index from generated review JSON")
    cache.add_argument("--outputs", default="outputs")
    cache.add_argument("--out")

    openapi = sub.add_parser("openapi", help="Emit the v0.11 OpenAPI-like API contract")
    openapi.add_argument("--out")

    args = parser.parse_args()
    if args.command == "openapi":
        emit(build_openapi_contract(), args.out)
        return

    results = load_review_results(args.outputs)
    if args.command == "contract-audit":
        emit(audit_result_contract(results), args.out)
    elif args.command == "trace-query":
        emit(query_findings(results, args.query, limit=args.limit), args.out)
    elif args.command == "snapshots":
        emit(build_golden_snapshot_manifest(results), args.out)
    elif args.command == "cache-index":
        emit(build_review_cache_index(results), args.out)


if __name__ == "__main__":
    main()
