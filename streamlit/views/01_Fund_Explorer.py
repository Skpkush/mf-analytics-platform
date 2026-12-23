"""
Fund Explorer — search the full ~14k fund universe, inspect a fund's
metrics + 5Y NAV + peer ranking. Degrades gracefully for AMFI funds
that hold only a single NAV snapshot (no time series / metrics).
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

PEER_COLUMNS = ["fund_name", "cagr_1y", "sharpe_ratio", "beta", "max_drawdown"]


def _pick_fund(directory: pd.DataFrame) -> pd.Series:
    """Let the visitor search for a fund and choose one.

    Args:
        directory: Every listed scheme.

    Returns:
        The chosen fund's row.
    """
    left, right = st.columns([2, 3])
    term = left.text_input("Search by fund or AMC", placeholder="Nifty, HDFC, Gold").strip()
    found = directory
    if term:
        found = directory[
            directory["fund_name"].str.contains(term, case=False, na=False, regex=False)
            | directory["amc"].fillna("").str.contains(term, case=False, na=False, regex=False)
        ]
    left.caption(f"{len(found):,} of {len(directory):,} funds match.")
    if found.empty:
        st.info("No funds match your search. Try a shorter word.")
        st.stop()

    # Funds with full history come first.
    found = found.sort_values(["n_obs", "fund_name"], ascending=[False, True])
    labels = {
        r.scheme_code: r.fund_name + (" (full history)" if r.n_obs > 1 else "")
        for r in found.itertuples()
    }
    code = right.selectbox("Choose a fund", list(labels), format_func=labels.get)
    return found[found["scheme_code"] == code].iloc[0]


def _show_metrics(fund: pd.Series) -> None:
    """Show return and risk cards for a fund.

    Args:
        fund: One row of fund metrics.
    """
    st.subheader("Return", anchor=False)
    ui.kpi_row([
        ui.Kpi("1 year", ui.number(fund["cagr_1y"], "%")),
        ui.Kpi("3 years, per year", ui.number(fund["cagr_3y"], "%")),
        ui.Kpi("5 years, per year", ui.number(fund["cagr_5y"], "%")),
        ui.Kpi("Alpha", ui.number(fund["alpha"], "%"), "Return beyond what beta explains."),
    ])
    st.subheader("Risk", anchor=False)
    ui.kpi_row([
        ui.Kpi("Volatility", ui.number(fund["std_dev_1y"], "%"),
               "How much daily returns vary, per year."),
        ui.Kpi("Worst fall", ui.number(fund["max_drawdown"], "%"), "Largest fall from a peak."),
        ui.Kpi("Beta", ui.number(fund["beta"]), "Sensitivity to the Nifty 50."),
        ui.Kpi("Sharpe", ui.number(fund["sharpe_ratio"]),
               "Return above the risk-free rate, per unit of volatility."),
    ])
    if fund["asset_class"] in charts.NO_SHARPE_CLASSES:
        st.caption(ui.LIQUID_NOTE)


def _show_peers(perf: pd.DataFrame, fund: pd.Series) -> None:
    """Rank the fund against others in its asset class.

    Args:
        perf: Metrics for every fund with full history.
        fund: The chosen fund's metrics.
    """
    peers = perf[perf["asset_class"] == fund["asset_class"]]
    st.header(f"Against other {fund['asset_class'].lower()} funds", anchor=False)
    if len(peers) < 2:
        st.caption("This is the only fund with full history in its asset class.")
        return
    ui.chart(charts.peer_bar(peers, "cagr_1y", fund["scheme_code"], "1Y return"))
    st.caption("The chosen fund is in navy.")
    ui.fund_table(peers.sort_values("cagr_1y", ascending=False), PEER_COLUMNS)


def main() -> None:
    """Render the page."""
    ui.page_header("Fund Explorer", "How has a fund performed, and how risky is it?")
    if not db.check_connection():
        st.error("No data source is available.")
        st.stop()

    directory = db.get_fund_directory()
    perf = db.get_fund_performance()
    row = _pick_fund(directory)
    code = row["scheme_code"]

    st.header(row["fund_name"], anchor=False)
    details = [code, row["amc"], row["asset_class"], row["sub_category"], row["plan_type"]]
    st.caption(" · ".join(str(x) for x in details if x and str(x) not in ("None", "nan")))

    if row["n_obs"] <= 1:
        has_nav = row["latest_nav"] is not None
        ui.kpi_row([
            ui.Kpi("Latest NAV", f"₹{float(row['latest_nav']):,.4f}" if has_nav else ui.NO_VALUE),
            ui.Kpi("NAV date", str(row["latest_nav_date"] or ui.NO_VALUE)),
        ])
        st.info(
            "This app stores **one NAV** for this scheme, so it can't show returns, risk or a "
            "chart. Daily AMFI history is used in the Advisor Shortlist.",
            icon=":material/info:",
        )
        ui.download("fund list", directory, "fund_directory.csv")
        return

    metrics = ui.without_meaningless_ratios(perf[perf["scheme_code"] == code])
    if metrics.empty:
        st.info("This fund has history, but its metrics are not available.")
    else:
        _show_metrics(metrics.iloc[0])

    st.header("NAV history", anchor=False)
    history = db.get_nav_history(code)
    if history.empty:
        st.info("No NAV history found.")
    else:
        ui.chart(charts.nav_line_chart(history))
    if not metrics.empty:
        _show_peers(perf, metrics.iloc[0])
    ui.download("fund metrics", perf, "fund_performance.csv")


if __name__ == "__main__":
    main()
