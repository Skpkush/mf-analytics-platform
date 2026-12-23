"""
Trend Explorer — what has a fund's NAV trend been doing?

Uses Prophet to separate trend from noise, then extends that trend as a
scenario. It is deliberately not presented as a price forecast: the
walk-forward backtest in docs/analysis/trend_backtest/ shows the model does
not beat a no-change baseline.
"""

from __future__ import annotations

import json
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

from scripts.ml.nav_trend import (  # noqa: E402
    MIN_HISTORY_DAYS,
    TREND_HORIZONS,
    TREND_SLOPE_DAYS,
    TrendResult,
    explore_trend,
)

BACKTEST_FILE = PROJECT_ROOT / "docs" / "analysis" / "trend_backtest" / "summary.json"
FLAT_TREND_LIMIT_PCT = 2.0  # Annualised growth inside this range reads as flat.


@st.cache_data(ttl=3600, show_spinner="Fitting the trend…")
def _trend(scheme_code: str) -> TrendResult | None:
    """Cache one Prophet fit per fund.

    Args:
        scheme_code: Ticker to explore.

    Returns:
        Trend result, or None when the history is too short.
    """
    series = db.get_nav_series(scheme_code)
    return None if len(series) < MIN_HISTORY_DAYS else explore_trend(series)


def _trend_state(growth_pct: float) -> str:
    """Label the fitted trend direction.

    Args:
        growth_pct: Annualised trend growth in percent.

    Returns:
        Rising, Flat or Falling.
    """
    if growth_pct > FLAT_TREND_LIMIT_PCT:
        return "Rising"
    return "Falling" if growth_pct < -FLAT_TREND_LIMIT_PCT else "Flat"


def _show_backtest(summary: dict[str, object]) -> None:
    """Show the model against two simple baselines.

    Args:
        summary: Parsed backtest summary.
    """
    rows = []
    for label, h in summary["horizons"].items():  # type: ignore[union-attr]
        rows.append({
            "Days ahead": label.removesuffix("d"),
            "Model error": h["mape_prophet"],
            "Error if NAV stays the same": h["mape_no_change"],
            "Error if last year's growth continues": h["mape_drift"],
            "80% band held": h["band_coverage_pct"],
        })
    table = pd.DataFrame(rows)
    percent = st.column_config.NumberColumn(format="%.1f%%")
    st.dataframe(
        table, column_config=dict.fromkeys(table.columns[1:], percent), width="stretch",
        hide_index=True,
    )


def main() -> None:
    """Render the page."""
    ui.page_header(
        "Trend Explorer",
        "What has a fund's trend been doing? **This describes the past. It is not a forecast.**",
    )

    if not db.check_connection():
        st.error("No data source is available.")
        st.stop()

    funds = db.get_funds_with_history()
    if funds.empty:
        st.warning("No funds have enough NAV history.")
        st.stop()

    labels = {r.scheme_code: r.fund_name for r in funds.itertuples()}
    c1, c2 = st.columns(2)
    code = c1.selectbox("Fund", funds["scheme_code"].tolist(), format_func=lambda c: labels[c])
    horizon = c2.segmented_control(
        "Extend the trend by", TREND_HORIZONS, default=TREND_HORIZONS[0], required=True,
        format_func=lambda d: f"{d} days",
    )

    result = _trend(code)
    if result is None:
        st.warning(f"Fewer than {MIN_HISTORY_DAYS} observations, so no trend was fitted.")
        st.stop()

    growth = result.annualised_trend()
    ui.kpi_row([
        ui.Kpi("Latest NAV", f"₹{float(result.history.iloc[-1]):,.2f}",
               f"On {result.history.index.max().date()}."),
        ui.Kpi("Direction", _trend_state(growth)),
        ui.Kpi("Trend growth", f"{growth:+.1f}% a year",
               f"Fitted trend over the last {TREND_SLOPE_DAYS} days, per year."),
        ui.Kpi("NAV against trend", f"{result.distance_from_trend():+.1f}%",
               "Positive means the latest NAV is above its fitted trend."),
    ])

    ui.chart(charts.trend_chart(result, horizon))

    st.header("Why this is not a forecast", anchor=False)
    if BACKTEST_FILE.exists():
        summary = json.loads(BACKTEST_FILE.read_text(encoding="utf-8"))
        st.write(
            f"We refit the model every quarter on {summary['funds']} ETFs, using only the data "
            f"available at the time, and scored {summary['scored_points']} outcomes. "
            "It lost to simply assuming the NAV "
            "stays where it is, at every horizon. Its 80% band also held far less often than "
            "80%. The dotted line shows where the past trend points, not where the NAV will go."
        )
        _show_backtest(summary)

    export = result.forecast.rename(columns={
        "ds": "date", "yhat": "trend_extended", "yhat_lower": "band_low", "yhat_upper": "band_high",
    })
    export.insert(0, "scheme_code", code)
    ui.download("trend data", export, f"trend_{code.replace('.', '_')}.csv")


if __name__ == "__main__":
    main()
