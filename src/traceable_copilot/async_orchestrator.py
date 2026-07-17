"""v0.11 asynchronous review orchestration model.

The production product will eventually review many models and rulepacks at once.
This module gives the prototype an inspectable async execution plan, trace spans,
and concurrency-safety invariants without needing a background service.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, asdict
from typing import Any, Awaitable, Callable


@dataclass(frozen=True)
class ReviewSpan:
    span_id: str
    parent_span_id: str | None
    name: str
    case_name: str
    simulated_duration_ms: float
    attributes: dict[str, Any]


async def run_limited(coros: list[Awaitable[Any]], *, concurrency: int = 4) -> list[Any]:
    """Run awaitables with a deterministic concurrency limit."""
    semaphore = asyncio.Semaphore(concurrency)

    async def _guarded(coro: Awaitable[Any]) -> Any:
        async with semaphore:
            return await coro

    return await asyncio.gather(*[_guarded(c) for c in coros])


async def async_map(items: list[Any], fn: Callable[[Any], Awaitable[Any]], *, concurrency: int = 4) -> list[Any]:
    """Small async map primitive used by tests and future batch review."""
    return await run_limited([fn(item) for item in items], concurrency=concurrency)


def build_async_orchestration_plan(results: dict[str, Any], *, target_concurrency: int = 4) -> dict[str, Any]:
    cases = {k: v for k, v in results.items() if not str(k).startswith("_")}
    spans: list[ReviewSpan] = []
    for index, (case_name, result) in enumerate(sorted(cases.items()), start=1):
        root_span_id = f"span-{index:03d}-root"
        finding_count = len(result.get("findings", []))
        risk = float(result.get("summary", {}).get("total_risk_score", 0) or 0)
        spans.append(ReviewSpan(root_span_id, None, "review_case", case_name, 3.0 + finding_count, {"finding_count": finding_count, "total_risk_score": risk}))
        spans.append(ReviewSpan(f"span-{index:03d}-rules", root_span_id, "deterministic_rule_engine", case_name, 2.0 + finding_count * 0.4, {"decision_authority": "rule_engine"}))
        spans.append(ReviewSpan(f"span-{index:03d}-trace", root_span_id, "traceability_enrichment", case_name, 1.0 + finding_count * 0.2, {"hashing": "sha256"}))
        spans.append(ReviewSpan(f"span-{index:03d}-exports", root_span_id, "report_exports", case_name, 1.0, {"formats": ["json", "markdown", "html", "tickets", "sarif_like"]}))
    serial_ms = sum(span.simulated_duration_ms for span in spans)
    case_durations = [sum(s.simulated_duration_ms for s in spans if s.case_name == c) for c in cases]
    parallel_batches = _ceil_div(len(case_durations), target_concurrency)
    estimated_parallel_ms = round(sum(sorted(case_durations, reverse=True)[i] for i in range(min(target_concurrency, len(case_durations)))) if len(case_durations) <= target_concurrency else sum(sorted(case_durations, reverse=True)[:target_concurrency]) * parallel_batches / max(1, target_concurrency), 2)
    return {
        "orchestration_version": "v0.11-async-review-orchestrator",
        "target_concurrency": target_concurrency,
        "case_count": len(cases),
        "span_count": len(spans),
        "simulated_serial_ms": round(serial_ms, 2),
        "estimated_parallel_ms": estimated_parallel_ms,
        "estimated_speedup": round(serial_ms / estimated_parallel_ms, 2) if estimated_parallel_ms else 1.0,
        "concurrency_controls": [
            "bounded asyncio semaphore",
            "immutable input payloads at review boundary",
            "content-addressed cache keys",
            "no shared mutable rule state during review execution",
        ],
        "spans": [asdict(span) for span in spans],
    }


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b) if b else a
