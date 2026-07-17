"""Generate the interactive executive dashboard from a design/drawing.

Usage:
    python generate_dashboard.py [design_path] [output_html] [--profile PROFILE]

Defaults to the bundled multi-discipline civic-centre demo, which exercises every
discipline and the coordination layer — the richest demo for a stakeholder.
"""

from __future__ import annotations

import json
import os
import sys

from src.traceable_copilot.dashboard_html import build_dashboard
from src.traceable_copilot.engine_service import review_drawing
from src.traceable_copilot.risk_index import compute_risk_profile

DEFAULT_DESIGN = "data/multidiscipline/building_demo.json"
DEFAULT_OUT = "CodeTraceAI_Review_Cockpit.html"


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    profile = next((a.split("=", 1)[1] for a in argv if a.startswith("--profile=")), None)
    design = args[0] if len(args) > 0 else DEFAULT_DESIGN
    out = args[1] if len(args) > 1 else DEFAULT_OUT

    review = review_drawing(design, explainer_backend="deterministic", code_profile=profile)
    profile_data = compute_risk_profile(review["findings"])
    ml = {}
    if os.path.exists("ml_artifacts/ml_metrics.json"):
        ml = json.load(open("ml_artifacts/ml_metrics.json"))
    path = build_dashboard(review, profile_data, ml, out)
    o = profile_data["overall"]
    print(f"wrote {path}")
    print(f"  compliance {o['compliance_rate']}% · {o['open_issues']} open issues · "
          f"{len(profile_data['disciplines_in_play'])} disciplines · "
          f"{sum(c.get('fail',0) for c in profile_data['coordination_matrix'].values())} coordination conflicts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
