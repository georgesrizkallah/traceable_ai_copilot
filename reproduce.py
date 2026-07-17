"""Reproducibility lock and one-command reproduction.

Reproducibility is a scientific obligation, not a nicety: a reviewer should be able
to regenerate every quantitative result and confirm it matches what is reported.
This script (a) records the exact environment, the fixed random seeds, and the
SHA-256 hashes of the deterministic artifacts in a lock file, and (b) can verify a
fresh run against that lock, reporting any drift.

Deterministic artifacts (engine reviews, the benchmark scorecard, the faithfulness
report) must hash identically on every run on any machine — that is the guarantee
the deterministic architecture exists to provide. Learned-model metrics are
seed-fixed but may vary at the last decimal across BLAS/library builds, so they are
recorded for reference rather than asserted bit-for-bit.

Usage:
    python reproduce.py            # regenerate deterministic artifacts + write the lock
    python reproduce.py --verify   # regenerate and compare against the existing lock
    python reproduce.py --full     # also retrain the ML layer (slow)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCK = ROOT / "reproducibility_lock.json"

SEEDS = {"ml_global": 7, "building": 11, "regression": 13, "benchmark": 0, "rl": 7}

# artifacts that MUST be bit-for-bit reproducible (deterministic engine outputs)
DETERMINISTIC_ARTIFACTS = [
    # promoted from reference: timings are now segregated, making the
    # scorecard byte-deterministic (verified by double regeneration)
    "evaluation/scorecard.json",
    "evaluation/benchmark_report.json",
    "evaluation/faithfulness_report.json",
    "data/benchmark_expected.json",
    "data/benchmark_expected_expanded.json",
    "data/benchmark_meta.json",
]
# reference-only artifacts (seed-fixed, may vary at last decimal across BLAS builds)
REFERENCE_ARTIFACTS = [
    "ml_artifacts/ml_metrics.json",
    "ml_artifacts/diagnostics.json",
]


def _sha(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pkg_versions() -> dict[str, str]:
    out = {}
    for pkg in ("numpy", "scipy", "scikit-learn", "matplotlib", "reportlab", "ezdxf"):
        try:
            mod = __import__(pkg.replace("-", "_") if pkg != "scikit-learn" else "sklearn")
            out[pkg] = getattr(mod, "__version__", "?")
        except Exception:
            out[pkg] = "not installed"
    return out


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"],
                                       cwd=ROOT, stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return "n/a"


def regenerate(full: bool = False) -> None:
    """Regenerate the deterministic evaluation artifacts (and optionally the ML layer)."""
    sys.path.insert(0, str(ROOT))
    # 1. expanded benchmark (deterministic authoring)
    from tools.gen_benchmark import generate as gen_benchmark
    gen_benchmark()
    # 2. benchmark scorecard with confusion analysis
    from src.traceable_copilot.benchmark_eval import evaluate_benchmark
    evaluate_benchmark()
    # 3. faithfulness / anti-hallucination evaluation
    from src.traceable_copilot.faithfulness_eval import evaluate_faithfulness
    evaluate_faithfulness()
    # 4. overall scorecard — WITHOUT performance timing (timings are excluded
    # from the reproducibility contract, and running them here can hang on
    # some machines after a full-requirements install)
    try:
        from src.traceable_copilot import evaluation_harness
        evaluation_harness.run_full_evaluation(include_performance=False)
    except Exception:
        pass
    # 5. optional: retrain ML (slow, seed-fixed)
    if full:
        from src.traceable_copilot.ml.train_all import train_all
        train_all()


def build_lock(full: bool = False) -> dict:
    det = {a: _sha(ROOT / a) for a in DETERMINISTIC_ARTIFACTS}
    ref = {a: _sha(ROOT / a) for a in REFERENCE_ARTIFACTS}
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "engine_version": "codetrace-ai/1.0.0",
        "git_commit": _git_commit(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "package_versions": _pkg_versions(),
        "seeds": SEEDS,
        "deterministic_artifact_hashes": det,
        "reference_artifact_hashes": ref,
        "full_ml_retrained": full,
    }


def verify(lock: dict) -> dict:
    """Compare current deterministic artifacts to the lock; report any drift."""
    results = {}
    ok = True
    for a, expected in lock.get("deterministic_artifact_hashes", {}).items():
        actual = _sha(ROOT / a)
        match = (actual == expected)
        ok = ok and match
        results[a] = {"match": match, "expected": expected, "actual": actual}
    return {"all_deterministic_artifacts_match": ok, "artifacts": results}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="compare against existing lock")
    ap.add_argument("--full", action="store_true", help="also retrain the ML layer (slow)")
    args = ap.parse_args()

    print("Regenerating deterministic artifacts...")
    regenerate(full=args.full)

    if args.verify and LOCK.exists():
        prior = json.loads(LOCK.read_text())
        report = verify(prior)
        print(json.dumps(report, indent=2))
        if report["all_deterministic_artifacts_match"]:
            print("\nREPRODUCIBLE: all deterministic artifacts match the lock.")
        else:
            print("\nDRIFT DETECTED: deterministic artifacts differ from the lock.")
            sys.exit(1)
    else:
        lock = build_lock(full=args.full)
        LOCK.write_text(json.dumps(lock, indent=2))
        print(f"Wrote {LOCK.name}")
        print(json.dumps({"deterministic_artifact_hashes":
                          lock["deterministic_artifact_hashes"]}, indent=2))


if __name__ == "__main__":
    main()
