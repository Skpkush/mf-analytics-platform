"""
Portfolio Analyzer — combine funds with allocation weights, compute
weighted metrics, plot the efficient frontier (Monte-Carlo) with the
current portfolio marked, score diversification and surface rule-based
rebalancing suggestions. Scoped to the 16 funds with NAV history.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import streamlit as st

APP_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = APP_DIR.parent
for p in (str(PROJECT_ROOT), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from utils import charts, db, metrics, ui  # noqa: E402

CONCENTRATION_LIMIT = 40.0  # % single-fund weight that triggers a trim suggestion
HIGH_BETA = 1.2
LOW_SHARPE = 0.5
MIN_FUNDS = 3
DEFAULT_FUNDS = 3
INPUTS_PER_ROW = 4


def _ask_weights(chosen: list[str], labels: dict[str, str]) -> dict[str, float]:
    """Ask for each fund's share.

    Args:
        chosen: Fund codes.
        labels: Fund names by code.

    Returns:
        Weights that sum to 1.
    """
    columns = st.columns(min(len(chosen), INPUTS_PER_ROW))
    raw = {
        code: columns[i % len(columns)].number_input(
            f"{labels[code]} (%)", 0.0, 100.0, round(100 / len(chosen), 1), step=5.0,
            key=f"w_{code}",
        )
        for i, code in enumerate(chosen)
    }
    total = sum(raw.values())
    if total <= 0:
        st.warning("The shares add up to 0%. Give at least one fund a share.")
        st.stop()
    if abs(total - 100) > 0.1:
        st.caption(f"The shares add up to {total:.1f}%, so they are scaled to 100%.")
    return {code: share / total for code, share in raw.items()}


def _show_mix(weights: dict[str, float]) -> None:
    """Compare the chosen mix with random mixes of the same funds.

    Args:
        weights: Weights that sum to 1.
    """
    if len(weights) < 2:
        st.caption("Choose 2 or more funds to compare mixes.")
        return
    prices = db.get_price_matrix(tuple(weights))
    if prices.shape[1] < 2 or prices.empty:
        st.caption("These funds don't share enough history to compare mixes.")
        return
    mean, cov = metrics.annualised_stats(prices)
    vector = np.array([weights[code] for code in prices.columns])
    annual_return, volatility = metrics.portfolio_risk_return(vector, mean, cov)
    score = metrics.diversification_score(prices)
    ui.kpi_row([
        ui.Kpi("Return per year", ui.number(annual_return, "%"),
               "Average daily return over the shared history, per year."),
        ui.Kpi("Volatility per year", ui.number(volatility, "%")),
        ui.Kpi("Diversification", ui.NO_VALUE if score is None else f"{score:.0f}/100",
               "Higher means the funds move together less."),
    ])
    ui.chart(charts.frontier_scatter(
        metrics.efficient_frontier(prices), current=(annual_return, volatility)
    ))
    st.caption("Each dot is a random mix of your funds, based on all the history they share.")


def _suggestions(
    weights: dict[str, float], combined: dict[str, float | None], labels: dict[str, str]
) -> list[str]:
    """List simple rule-based checks. They are not advice.

    Args:
        weights: Weights that sum to 1.
        combined: Weighted metrics. A missing Sharpe is skipped.
        labels: Fund names by code.

    Returns:
        One line per check that found something.
    """
    found = [
        f"**{labels[code]}** is {share * 100:.0f}% of the portfolio, above the "
        f"{CONCENTRATION_LIMIT:.0f}% limit used here."
        for code, share in weights.items() if share * 100 > CONCENTRATION_LIMIT
    ]
    beta, sharpe = combined.get("beta"), combined.get("sharpe_ratio")
    if beta is not None and beta > HIGH_BETA:
        found.append(f"Beta is **{beta:.2f}**, so this mix moves more than the market.")
    if sharpe is not None and sharpe < LOW_SHARPE:
        found.append(f"Sharpe is **{sharpe:.2f}**, so past returns were low for the risk taken.")
    if len(weights) < MIN_FUNDS:
        found.append(f"Fewer than {MIN_FUNDS} funds. Another asset class could spread the risk.")
    return found or ["Nothing stands out on concentration, beta or Sharpe."]


def main() -> None:
    """Render the page."""
    if not db.check_connection():
        st.error("No data source is available.")
        st.stop()
    funds, perf = db.get_funds_with_history(), db.get_fund_performance()
    if funds.empty:
        st.warning("No funds have enough history.")
        st.stop()

    ui.page_header(
        "Portfolio Analyzer",
        "How would a mix of funds have behaved? Choose from the "
        f"**{len(funds)} ETFs and indices** with full history.",
        perf["as_of_date"].max(),
    )
    labels = {r.scheme_code: r.fund_name for r in funds.itertuples()}
    chosen = st.multiselect(
        "Funds", list(labels), default=list(labels)[:DEFAULT_FUNDS], format_func=labels.get,
    )
    if not chosen:
        st.info("Choose at least one fund.")
        st.stop()
    weights = _ask_weights(chosen, labels)

    combined = metrics.weighted_portfolio_metrics(perf, weights)
    held = perf[perf["scheme_code"].isin(chosen)]
    has_liquid = held["asset_class"].isin(charts.NO_SHARPE_CLASSES).any()
    if has_liquid:
        combined["sharpe_ratio"] = None

    st.header("Your mix", anchor=False)
    ui.kpi_row([
        ui.Kpi("1Y return", ui.number(combined.get("cagr_1y"), "%")),
        ui.Kpi("Volatility", ui.number(combined.get("std_dev_1y"), "%")),
        ui.Kpi("Worst fall", ui.number(combined.get("max_drawdown"), "%")),
        ui.Kpi("Beta", ui.number(combined.get("beta"))),
        ui.Kpi("Sharpe", ui.number(combined.get("sharpe_ratio"))),
    ])
    st.caption(
        "Weighted averages of each fund's own figures. Return and volatility cover the last "
        "year."
    )
    if has_liquid:
        st.caption(ui.LIQUID_NOTE)
    missing = held.loc[held["std_dev_1y"].isna(), "fund_name"]
    if not missing.empty:
        st.caption(ui.MISSING_RISK_NOTE.format(names=" and ".join(missing)))
    st.subheader("Checks", anchor=False)
    st.markdown("\n".join(f"- {line}" for line in _suggestions(weights, combined, labels)))
    ui.chart(charts.allocation_pie(
        {labels[code]: round(share * 100, 1) for code, share in weights.items()}
    ))

    st.header("Could another mix do better?", anchor=False)
    _show_mix(weights)
    st.caption(ui.DISCLAIMER)
    ui.download("fund metrics", held, "portfolio_funds.csv")


if __name__ == "__main__":
    main()
