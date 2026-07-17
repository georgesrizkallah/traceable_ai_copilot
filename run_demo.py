"""Run all bundled benchmark cases and write traceable reports to outputs/."""

from __future__ import annotations

from pathlib import Path

from src.traceable_copilot.cli import batch_review

ROOT = Path(__file__).parent
CASES_DIR = ROOT / "data" / "cases"
RULES = ROOT / "data" / "rules.json"
CLAUSES = ROOT / "data" / "clause_bank.json"
OCCUPANCY = ROOT / "data" / "occupancy_profiles.json"
EXPECTED = ROOT / "data" / "benchmark_expected.json"
OUT = ROOT / "outputs"


def main() -> None:
    print("Running incubator-grade traceable review benchmark...\n")
    results = batch_review(str(CASES_DIR), str(RULES), str(CLAUSES), str(OUT), str(OCCUPANCY), str(EXPECTED))
    for name, result in results.items():
        if name.startswith("_"):
            continue
        summary = result["summary"]
        print(
            f"{name}: fail={summary.get('fail', 0)}, warning={summary.get('warning', 0)}, "
            f"info={summary.get('info', 0)}, max_risk={summary.get('max_risk_score', 0)}"
        )
    evaluation = results.get("_benchmark_evaluation", {})
    if evaluation:
        print(f"\nBenchmark: recall={evaluation.get('rule_recall')}, precision={evaluation.get('rule_precision')}")
    print(f"Reports, JSON, HTML, benchmark, and IDS-like XML written to: {OUT}")


if __name__ == "__main__":
    main()
