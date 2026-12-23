"""
SIP Calculator — maturity / wealth-gain / XIRR for a monthly SIP, a
3-scenario comparison, and risk-profile fund picks (from the 16 funds
with computed metrics). Pure-math core lives in utils/metrics.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

import streamlit as st

APP_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = APP_DIR.parent
for p in (str(PROJECT_ROOT), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from utils import charts, db, ui  # noqa: E402
from utils.metrics import sip_growth_schedule, sip_projection, sip_xirr  # noqa: E402

# Risk profile -> risk levels, which come from 1-year volatility.
RISK_TIER_MAP = {
    "Conservative": ["Very Low", "Low"],
    "Moderate": ["Medium"],
    "Aggressive": ["High", "Very High"],
}
SCENARIO_RETURNS = {"Conservative": 8.0, "Moderate": 12.0, "Aggressive": 15.0}
MAX_PICKS = 5
PICK_COLUMNS = ["fund_name", "asset_class", "risk_tier", "cagr_1y", "sharpe_ratio",
                "std_dev_1y", "max_drawdown"]


def _show_scenarios(monthly: int, years: int) -> None:
    """Compare three return assumptions for the same SIP.

    Args:
        monthly: Monthly amount in rupees.
        years: Length of the SIP.
    """
    rows = []
    for column, (name, default) in zip(st.columns(3), SCENARIO_RETURNS.items(), strict=True):
        rate = column.number_input(f"{name} return (%)", 1.0, 25.0, default, 0.5)
        projection = sip_projection(monthly, years, rate)
        rows.append({"label": f"{name} ({rate:.1f}%)", **projection})
    scenarios = pd.DataFrame(rows)
    ui.chart(charts.scenario_compare_chart(scenarios))
    st.dataframe(
        pd.DataFrame({
            "Scenario": scenarios["label"],
            "Invested": scenarios["invested"].map(ui.rupees),
            "Final value": scenarios["maturity"].map(ui.rupees),
            "Gain": scenarios["gain"].map(ui.rupees),
        }),
        width="stretch", hide_index=True,
    )


def _show_funds() -> None:
    """List funds whose past volatility matches a risk profile."""
    profile = st.segmented_control(
        "Your risk profile", list(RISK_TIER_MAP), default="Moderate", required=True,
    )
    if not db.check_connection():
        st.info("Fund examples need data, which is not available right now.")
        return
    risk = db.get_risk_summary()
    tiers = RISK_TIER_MAP[profile]
    matches = risk[risk["risk_tier"].isin(tiers) & ~risk["is_benchmark"]]
    picks = matches.sort_values("sharpe_ratio", ascending=False).head(MAX_PICKS)
    if picks.empty:
        st.caption(f"No ETFs have a {' or '.join(tiers).lower()} risk level.")
        return
    ui.fund_table(picks, PICK_COLUMNS)
    st.caption(f"From the app's ETFs only, highest Sharpe first. {ui.DISCLAIMER}")
    if picks["asset_class"].isin(charts.NO_SHARPE_CLASSES).any():
        st.caption(ui.LIQUID_NOTE)


def main() -> None:
    """Render the page."""
    ui.page_header(
        "SIP Calculator",
        "What could a monthly investment grow to? **Returns are assumed, not guaranteed.**",
    )
    amount, length, rate = st.columns(3, gap="medium")
    monthly = amount.number_input("Monthly amount (₹)", 500, 1_000_000, 10_000, step=500)
    years = length.slider("Years", 1, 40, 15)
    expected = rate.slider("Expected return per year (%)", 1.0, 25.0, 12.0, 0.5)

    projection = sip_projection(monthly, years, expected)
    xirr = sip_xirr(monthly, years, expected)
    ui.kpi_row([
        ui.Kpi("Final value", ui.rupees(projection["maturity"])),
        ui.Kpi("You invest", ui.rupees(projection["invested"])),
        ui.Kpi("Gain", ui.rupees(projection["gain"]),
               f"Final value is {projection['multiple']:.2f} times what you invest."),
        ui.Kpi("XIRR", ui.number(xirr, "%"),
               "Yearly return on your dated payments. It is above the rate you enter because "
               "that rate is compounded monthly."),
    ])
    schedule = sip_growth_schedule(monthly, years, expected)
    ui.chart(charts.sip_growth_chart(schedule))

    st.header("Compare scenarios", anchor=False)
    _show_scenarios(monthly, years)

    st.header("Funds by risk level", anchor=False)
    _show_funds()
    ui.download("growth schedule", schedule, "sip_growth_schedule.csv")


if __name__ == "__main__":
    main()
