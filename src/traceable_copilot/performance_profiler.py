"""Small deterministic performance profiler for code-based demo outputs."""

from __future__ import annotations

import statistics
import time
from typing import Any, Callable


def benchmark_callable(fn: Callable[[], Any], iterations: int = 25) -> dict[str, Any]:
    durations_ms: list[float] = []
    last_result: Any = None
    for _ in range(iterations):
        start = time.perf_counter()
        last_result = fn()
        durations_ms.append((time.perf_counter() - start) * 1000.0)
    return {
        "profiler_version": "v0.10-local-deterministic-profiler",
        "iterations": iterations,
        "mean_ms": round(statistics.mean(durations_ms), 3),
        "median_ms": round(statistics.median(durations_ms), 3),
        "p95_ms": round(_percentile(durations_ms, 0.95), 3),
        "min_ms": round(min(durations_ms), 3),
        "max_ms": round(max(durations_ms), 3),
        "last_result_type": type(last_result).__name__,
    }


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    idx = min(len(values) - 1, max(0, int(round((len(values) - 1) * q))))
    return values[idx]
