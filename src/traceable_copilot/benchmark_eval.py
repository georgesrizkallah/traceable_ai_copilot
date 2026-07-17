"""Rigorous benchmark evaluation with confusion analysis.

Upgrades the headline recall/precision into a defensible evaluation: it scores the
engine against the independently-authored expected findings and breaks the result
down by difficulty tier and by individual check type (a per-rule confusion table
of true positives, false positives and false negatives). Negative-control cases
(fully compliant designs that must yield nothing) are included so precision is
measured honestly, not just recall.
"""

from __future__ import annotations

import glob
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def _f1(p: float, r: float) -> float:
    return round(2 * p * r / (p + r), 4) if (p + r) else 0.0


def evaluate_benchmark(out_dir: str | None = None) -> dict[str, Any]:
    from .loader import load_json
    from .rule_engine import run_checks

    rules = load_json(str(ROOT / "data" / "rules.json"))
    occ = load_json(str(ROOT / "data" / "occupancy_profiles.json"))
    expected = json.loads((ROOT / "data" / "benchmark_expected.json").read_text())
    exp_path = ROOT / "data" / "benchmark_expected_expanded.json"
    if exp_path.exists():
        expected.update(json.loads(exp_path.read_text()))
    meta_path = ROOT / "data" / "benchmark_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    per_type = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    per_tier = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0, "cases": 0})
    tot = {"tp": 0, "fp": 0, "fn": 0}
    case_rows = []
    negative_controls = {"count": 0, "clean": 0}

    for cf in sorted(glob.glob(str(ROOT / "data" / "cases" / "*.json"))):
        name = Path(cf).name
        exp = set(expected.get(name, {}).get("expected_check_types", []))
        tier = meta.get(name, {}).get("tier", "unspecified")
        design = load_json(cf)
        actual = {f["check_type"] for f in run_checks(design, rules, occupancy_profile=occ)
                  if f.get("check_type") and f.get("status") in ("fail", "warning")}
        tp = exp & actual
        fp = actual - exp
        fn = exp - actual
        per_tier[tier]["cases"] += 1
        for s, ids in (("tp", tp), ("fp", fp), ("fn", fn)):
            tot[s] += len(ids)
            per_tier[tier][s] += len(ids)
            for cid in ids:
                per_type[cid][s] += 1
        if not exp:                       # negative control
            negative_controls["count"] += 1
            if not actual:
                negative_controls["clean"] += 1
        case_rows.append({"case": name, "tier": tier, "expected": len(exp),
                          "true_positive": len(tp), "false_positive": len(fp),
                          "false_negative": len(fn)})

    def pr(c):
        p = c["tp"] / (c["tp"] + c["fp"]) if (c["tp"] + c["fp"]) else 1.0
        r = c["tp"] / (c["tp"] + c["fn"]) if (c["tp"] + c["fn"]) else 1.0
        return round(p, 4), round(r, 4)

    gp, gr = pr(tot)
    tiers = {}
    for t, c in sorted(per_tier.items()):
        p, r = pr(c)
        tiers[t] = {"cases": c["cases"], "precision": p, "recall": r, "f1": _f1(p, r),
                    "tp": c["tp"], "fp": c["fp"], "fn": c["fn"]}
    confusion = {}
    for cid, c in sorted(per_type.items(), key=lambda kv: (-(kv[1]["tp"] + kv[1]["fn"]), kv[0])):
        p, r = pr(c)
        confusion[cid] = {"tp": c["tp"], "fp": c["fp"], "fn": c["fn"],
                          "precision": p, "recall": r, "f1": _f1(p, r)}

    result = {
        "n_cases": len(case_rows),
        "overall": {"precision": gp, "recall": gr, "f1": _f1(gp, gr), **tot},
        "by_tier": tiers,
        "per_check_type_confusion": confusion,
        "negative_controls": negative_controls,
        "cases": case_rows,
    }

    art = Path(out_dir) if out_dir else ROOT / "evaluation"
    art.mkdir(exist_ok=True)
    (art / "benchmark_report.json").write_text(json.dumps(result, indent=2))
    _plot(confusion, tiers, art)
    return result


def _plot(confusion, tiers, art: Path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        items = list(confusion.items())[:14]
        names = [k for k, _ in items][::-1]
        tp = [v["tp"] for _, v in items][::-1]
        fp = [v["fp"] for _, v in items][::-1]
        fn = [v["fn"] for _, v in items][::-1]
        fig, ax = plt.subplots(1, 2, figsize=(12, 5))
        y = range(len(names))
        ax[0].barh(y, tp, color="#1e8449", label="true positive")
        ax[0].barh(y, fp, left=tp, color="#c0392b", label="false positive")
        ax[0].barh(y, fn, left=[a + b for a, b in zip(tp, fp)], color="#d68910", label="false negative")
        ax[0].set_yticks(list(y)); ax[0].set_yticklabels(names, fontsize=7)
        ax[0].set_title("Per-check-type confusion"); ax[0].legend(fontsize=8); ax[0].grid(axis="x", alpha=0.3)
        ts = list(tiers.keys())
        ax[1].bar([t + "\nP" for t in ts], [tiers[t]["precision"] for t in ts], width=0.4, color="#2563a8", label="precision")
        ax[1].bar([t + "\nR" for t in ts], [tiers[t]["recall"] for t in ts], width=0.4, color="#6c3483", label="recall")
        ax[1].set_ylim(0, 1.05); ax[1].set_title("Precision / recall by difficulty tier")
        ax[1].legend(fontsize=8); ax[1].grid(axis="y", alpha=0.3)
        plt.tight_layout(); plt.savefig(art / "benchmark_confusion.png", dpi=120); plt.close()
    except Exception:
        pass


if __name__ == "__main__":
    r = evaluate_benchmark()
    print(f"cases: {r['n_cases']}")
    o = r["overall"]
    print(f"overall: precision {o['precision']}  recall {o['recall']}  F1 {o['f1']}  "
          f"(TP {o['tp']} FP {o['fp']} FN {o['fn']})")
    print("by tier:")
    for t, c in r["by_tier"].items():
        print(f"  {t:12} cases={c['cases']:2} P={c['precision']} R={c['recall']} F1={c['f1']}")
    nc = r["negative_controls"]
    print(f"negative controls: {nc['clean']}/{nc['count']} produced zero findings (no false alarms)")
