"""
Risk Dashboard — return against volatility, Sharpe, worst falls and beta for
the funds with full NAV history.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = APP_DIR.parent
for p in (str(PROJECT_ROOT), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from utils import charts, db, ui  # noqa: E402

RISK_COLUMNS = [
    "fund_name", "asset_class", "cagr_1y", "std_dev_1y", "sharpe_ratio", "sortino_ratio",
    "beta", "alpha", "max_drawdown",
]


def main() -> None:
    """Render the page."""
    if not db.check_connection():
        st.error("No data source is available.")
        st.stop()
    perf = db.get_fund_performance()
    if perf.empty:
        st.warning("No risk metrics are available.")
        st.stop()

    ui.page_header(
        "Risk Dashboard",
        "Which funds paid for the risk they took? Covers the "
        f"**{perf['scheme_code'].nunique()} ETFs and indices** with full history.",
        perf["as_of_date"].max(),
    )
    classes = sorted(perf["asset_class"].dropna().unique())
    picked = st.pills("Asset class", classes, selection_mode="multi", default=classes)
    view = perf[perf["asset_class"].isin(picked)] if picked else perf

    missing = view.loc[view["std_dev_1y"].isna(), "fund_name"]
    if not missing.empty:
        st.caption(ui.MISSING_RISK_NOTE.format(names=" and ".join(missing)))
    ui.chart(charts.risk_return_scatter(view))
    ui.chart(charts.sharpe_heatmap(view))
    st.caption(ui.LIQUID_NOTE)
    ui.chart(charts.drawdown_bar(view))
    ui.chart(charts.beta_ladder(view))
    st.caption("The dotted line is the Nifty 50, which has a beta of 1.")

    st.header("All risk metrics", anchor=False)
    table = view.sort_values("cagr_1y", ascending=False)
    ui.fund_table(table, RISK_COLUMNS)
    ui.download("risk data", table[["scheme_code", *RISK_COLUMNS]], "risk_dashboard.csv")


if __name__ == "__main__":
    main()
