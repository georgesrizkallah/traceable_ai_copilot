"""Venture finance and GTM model for CodeTrace AI v0.8."""

from __future__ import annotations

from typing import Any


def build_research_cost_model(*, months: int = 36, starting_pilots: int = 2) -> dict[str, Any]:
    plans = {
        "pilot": {"monthly_price_usd": 750, "gross_margin": 0.72},
        "team": {"monthly_price_usd": 2400, "gross_margin": 0.82},
        "enterprise": {"monthly_price_usd": 7200, "gross_margin": 0.86},
    }
    rows: list[dict[str, Any]] = []
    pilots = starting_pilots
    team = 0
    enterprise = 0
    cumulative_cash = -60000.0
    break_even_month = None
    for month in range(1, months + 1):
        # Conservative startup-style expansion curve, not a forecast guarantee.
        if month % 3 == 0:
            pilots += 1
        if month >= 7 and month % 4 == 0 and pilots > 1:
            pilots -= 1
            team += 1
        if month >= 15 and month % 6 == 0 and team > 2:
            team -= 1
            enterprise += 1
        revenue = pilots * plans["pilot"]["monthly_price_usd"] + team * plans["team"]["monthly_price_usd"] + enterprise * plans["enterprise"]["monthly_price_usd"]
        gross_profit = pilots * plans["pilot"]["monthly_price_usd"] * plans["pilot"]["gross_margin"] + team * plans["team"]["monthly_price_usd"] * plans["team"]["gross_margin"] + enterprise * plans["enterprise"]["monthly_price_usd"] * plans["enterprise"]["gross_margin"]
        burn = 9500 + min(month, 18) * 550 + max(0, month - 18) * 900
        net = gross_profit - burn
        cumulative_cash += net
        if break_even_month is None and net >= 0:
            break_even_month = month
        rows.append({
            "month": month,
            "pilot_customers": pilots,
            "team_customers": team,
            "enterprise_customers": enterprise,
            "mrr_usd": round(revenue, 2),
            "arr_run_rate_usd": round(revenue * 12, 2),
            "gross_profit_usd": round(gross_profit, 2),
            "operating_burn_usd": round(burn, 2),
            "net_cash_flow_usd": round(net, 2),
            "cumulative_cash_position_usd": round(cumulative_cash, 2),
        })
    final = rows[-1]
    max_cash_need = abs(min(r["cumulative_cash_position_usd"] for r in rows))
    return {
        "model": "research_cost_model_report_v0.8",
        "disclaimer": "Scenario model for incubator planning, not audited financial advice or a guarantee.",
        "pricing_plans": plans,
        "summary": {
            "month_12_arr_run_rate_usd": rows[11]["arr_run_rate_usd"],
            "month_24_arr_run_rate_usd": rows[23]["arr_run_rate_usd"],
            "month_36_arr_run_rate_usd": final["arr_run_rate_usd"],
            "break_even_month": break_even_month,
            "estimated_seed_need_usd": round(max_cash_need * 1.25, 0),
            "primary_growth_driver": "conversion from paid pilots into team/enterprise rulepack subscriptions",
        },
        "unit_economics": {
            "target_ltv_to_cac_ratio": 3.5,
            "target_gross_margin_after_cloud": ">75%",
            "expansion_levers": ["additional rulepacks", "seats", "projects reviewed", "enterprise audit controls", "integration connectors"],
        },
        "monthly_projection": rows,
    }
