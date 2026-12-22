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

from utils import charts, db  # noqa: E402
from utils.metrics import NAVY  # noqa: E402
from scripts.ml.nav_trend import (  # noqa: E402
    MIN_HISTORY_DAYS,
    TREND_HORIZONS,
    TREND_SLOPE_DAYS,
    TrendResult,
    explore_trend,
)

st.set_page_config(page_title="Trend Explorer", page_icon="📈", layout="wide")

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


def _backtest_table(summary: dict[str, object]) -> pd.DataFrame:
    """Build the model-versus-baseline table from the backtest summary.

    Args:
        summary: Parsed backtest summary.

    Returns:
        One row per horizon.
    """
    rows = []
    for label, h in summary["horizons"].items():  # type: ignore[union-attr]
        rows.append({
            "Horizon": label,
            "Prophet error %": h["mape_prophet"],
            "No-change error %": h["mape_no_change"],
            "Trailing-growth error %": h["mape_drift"],
            "80% band actually held %": h["band_coverage_pct"],
        })
    return pd.DataFrame(rows)


def main() -> None:
    """Render the page."""
    st.markdown(f"<h1 style='color:{NAVY}'>📈 Trend Explorer</h1>", unsafe_allow_html=True)
    st.caption("What has this fund's trend been doing? This page describes the past. It does "
               "not predict a NAV, and it is not advice.")

    if not db.check_connection():
        st.error("⚠️ No data source is available.")
        st.stop()

    funds = db.get_funds_with_history()
    if funds.empty:
        st.warning("No funds have enough NAV history.")
        st.stop()

    labels = {r.scheme_code: f"{r.fund_name} ({r.scheme_code})" for r in funds.itertuples()}
    c1, c2 = st.columns([3, 1])
    code = c1.selectbox("Fund", funds["scheme_code"].tolist(), format_func=lambda c: labels[c])
    horizon = c2.radio(
        "Extend trend by", TREND_HORIZONS, format_func=lambda d: f"{d} days", horizontal=True,
    )

    result = _trend(code)
    if result is None:
        st.warning(f"Fewer than {MIN_HISTORY_DAYS} observations, so no trend was fitted.")
        st.stop()

    growth = result.annualised_trend()
    row = st.container(horizontal=True, gap="medium")  # Wraps on small screens.
    row.metric("Latest NAV", f"₹{float(result.history.iloc[-1]):,.2f}", width="content",
               help=f"As of {result.history.index.max().date()}")
    row.metric("Trend direction", _trend_state(growth), width="content")
    row.metric("Trend growth", f"{growth:+.1f}% a year", width="content",
               help=f"Fitted trend over the last {TREND_SLOPE_DAYS} days, annualised.")
    row.metric("NAV vs trend", f"{result.distance_from_trend():+.1f}%", width="content",
               help="Positive means the latest NAV sits above its fitted trend.")

    st.plotly_chart(charts.trend_chart(result, horizon), width="stretch")

    st.subheader("Why this is not called a forecast")
    if BACKTEST_FILE.exists():
        summary = json.loads(BACKTEST_FILE.read_text(encoding="utf-8"))
        st.write(
            f"We refit the model every quarter on {summary['funds']} ETFs, using only the data "
            f"available at the time, and scored {summary['scored_points']} outcomes. "
            "It lost to simply assuming the NAV "
            "stays where it is, at every horizon. Its 80% band also held far less often than "
            "80%. The dashed line shows where the past trend points, not where the NAV will go."
        )
        st.dataframe(_backtest_table(summary), width="stretch", hide_index=True)

    export = result.forecast.rename(columns={
        "ds": "date", "yhat": "trend_extended", "yhat_lower": "band_low", "yhat_upper": "band_high",
    })
    export.insert(0, "scheme_code", code)
    st.download_button(
        "⬇️ Download trend data (CSV)",
        export.to_csv(index=False).encode("utf-8"),
        file_name=f"trend_{code.replace('.', '_')}.csv",
        mime="text/csv",
    )


if __name__ == "__main__":
    main()
