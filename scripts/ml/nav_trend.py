"""
================================================================
ML: NAV Trend Exploration (Prophet)
================================================================
Decomposes a fund's historical NAV into a fitted trend and yearly
seasonality, then extends that trend 30 / 60 / 90 days as a scenario
band. The output answers "what has this fund been doing?". It does
not answer "where will this NAV be?".

Why it is not called a forecast: a walk-forward backtest
(scripts/ml/backtest_nav_trend.py) shows Prophet does not beat a
no-change baseline on these funds.

Only the Yahoo ETF/benchmark tickers in Fact_NAV carry a daily series
in the deployed database.

Reusable API (imported by the Streamlit app and the backtest):
    get_connection()                 -> psycopg2 connection
    list_trend_funds(conn)           -> list[FundRef]
    load_nav_series(conn, code)      -> pd.Series  (DatetimeIndex)
    explore_trend(series, ...)       -> TrendResult

Usage:
    python scripts/ml/nav_trend.py --fund-code NIFTYBEES.NS
    python scripts/ml/nav_trend.py --fund-code GOLDBEES.NS --save
================================================================
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import psycopg2
from dotenv import load_dotenv

# ----------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------
PROJECT_ROOT = Path(__file__).parent.parent.parent
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
load_dotenv(PROJECT_ROOT / ".env")

# Scenario horizons shown in the dashboard (calendar days)
TREND_HORIZONS: tuple[int, ...] = (30, 60, 90)
MAX_HORIZON_DAYS = max(TREND_HORIZONS)

# Prophet needs a reasonable history to learn trend + yearly seasonality.
# 200 trading days mirrors the 1-year threshold used in metrics_returns.py.
MIN_HISTORY_DAYS = 200

# Calendar days used to read the current slope of the fitted trend.
TREND_SLOPE_DAYS = 90

# Width of the Prophet uncertainty interval (0.80 = 80% band).
DEFAULT_INTERVAL_WIDTH = 0.80

# Only these Fact_NAV sources have a genuine daily time series.
YAHOO_SOURCES = ("yahoo_etf", "yahoo_benchmark")

# ----------------------------------------------------------------
# Logging  (mute Prophet/cmdstanpy chatter — INFO floods stdout)
# ----------------------------------------------------------------
for _noisy in ("prophet", "cmdstanpy", "stanio"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

_stream_handler = logging.StreamHandler(sys.stdout)
_stream_handler.setFormatter(
    logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
)
if hasattr(_stream_handler.stream, "reconfigure"):
    try:
        _stream_handler.stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "nav_trend.log", encoding="utf-8"),
        _stream_handler,
    ],
)
logger = logging.getLogger("nav_trend")


# ----------------------------------------------------------------
# Data classes
# ----------------------------------------------------------------
@dataclass(frozen=True)
class FundRef:
    """A fund with enough history for trend exploration."""

    fund_key: int
    scheme_code: str
    fund_name: str
    n_obs: int


@dataclass
class TrendResult:
    """Output of a single Prophet fit.

    Attributes:
        scheme_code: Fund ticker the result belongs to.
        history: Observed NAV series (DatetimeIndex -> nav).
        forecast: Future-only frame with columns
            ['ds', 'yhat', 'yhat_lower', 'yhat_upper'] for MAX_HORIZON_DAYS.
        interval_width: Width of the scenario band (e.g. 0.80).
        fitted: In-sample frame with columns ['ds', 'trend', 'yhat'].
    """

    scheme_code: str
    history: pd.Series
    forecast: pd.DataFrame
    interval_width: float
    fitted: pd.DataFrame

    def annualised_trend(self, window_days: int = TREND_SLOPE_DAYS) -> float:
        """Return the fitted trend's recent growth rate, annualised, in percent.

        Args:
            window_days: Calendar days of trend to measure.

        Returns:
            Annualised growth of the fitted trend line over the window.
        """
        trend = self.fitted.set_index("ds")["trend"]
        recent = trend[trend.index >= trend.index.max() - pd.Timedelta(days=window_days)]
        span_years = (recent.index[-1] - recent.index[0]).days / 365.25
        return float(((recent.iloc[-1] / recent.iloc[0]) ** (1 / span_years) - 1) * 100)

    def distance_from_trend(self) -> float:
        """Return the percent gap between the latest NAV and the fitted trend."""
        return float((self.history.iloc[-1] / self.fitted["trend"].iloc[-1] - 1) * 100)

    def at_horizon(self, days: int) -> dict[str, float]:
        """Return the trend scenario and band bounds `days` after the last actual."""
        horizon_date = self.history.index.max() + pd.Timedelta(days=days)
        # Nearest scenario row on or before the horizon date.
        window = self.forecast[self.forecast["ds"] <= horizon_date]
        row = (window.iloc[-1] if not window.empty else self.forecast.iloc[-1])
        return {
            "date": row["ds"],
            "yhat": float(row["yhat"]),
            "yhat_lower": float(row["yhat_lower"]),
            "yhat_upper": float(row["yhat_upper"]),
        }


# ----------------------------------------------------------------
# DB helpers
# ----------------------------------------------------------------
def get_connection() -> psycopg2.extensions.connection:
    """Open a connection to mf_analytics using .env credentials."""
    return psycopg2.connect(
        host=os.getenv("LOCAL_DB_HOST", "localhost"),
        port=int(os.getenv("LOCAL_DB_PORT", "5432")),
        dbname=os.getenv("LOCAL_DB_NAME", "mf_analytics"),
        user=os.getenv("LOCAL_DB_USER", "postgres"),
        password=os.getenv("LOCAL_DB_PASSWORD", ""),
    )


def list_trend_funds(conn: psycopg2.extensions.connection) -> list[FundRef]:
    """Return Yahoo funds with at least MIN_HISTORY_DAYS of NAV history.

    Ordered by fund_name so the Streamlit dropdown reads naturally.
    """
    query = """
        SELECT df.fund_key, df.scheme_code, df.fund_name, COUNT(*) AS n_obs
        FROM dbo.Fact_NAV fn
        JOIN dbo.Dim_Fund df ON df.fund_key = fn.fund_key
        WHERE fn.source IN %s
        GROUP BY df.fund_key, df.scheme_code, df.fund_name
        HAVING COUNT(*) >= %s
        ORDER BY df.fund_name
    """
    with conn.cursor() as cur:
        cur.execute(query, (YAHOO_SOURCES, MIN_HISTORY_DAYS))
        rows = cur.fetchall()
    funds = [FundRef(fk, code, name, n) for fk, code, name, n in rows]
    logger.info(f"{len(funds)} funds with enough history (>= {MIN_HISTORY_DAYS} obs)")
    return funds


def load_nav_series(
    conn: psycopg2.extensions.connection,
    scheme_code: str,
) -> pd.Series:
    """Load a single fund's NAV time series from Fact_NAV.

    Args:
        conn: Active psycopg2 connection.
        scheme_code: Fund ticker (e.g. 'NIFTYBEES.NS').

    Returns:
        NAV values indexed by pd.Timestamp, sorted ascending, de-duplicated.

    Raises:
        ValueError: If the fund has no NAV rows.
    """
    query = """
        SELECT dd.full_date, fn.nav
        FROM dbo.Fact_NAV fn
        JOIN dbo.Dim_Date dd ON dd.date_key = fn.date_key
        JOIN dbo.Dim_Fund df ON df.fund_key = fn.fund_key
        WHERE df.scheme_code = %s
        ORDER BY dd.full_date
    """
    with conn.cursor() as cur:
        cur.execute(query, (scheme_code,))
        rows = cur.fetchall()

    if not rows:
        raise ValueError(f"No NAV history for '{scheme_code}'")

    series = pd.Series(
        [float(nav) for _, nav in rows],
        index=pd.DatetimeIndex([pd.Timestamp(d) for d, _ in rows]),
        name=scheme_code,
        dtype=float,
    )
    # Collapse any accidental duplicate dates (keep last).
    series = series[~series.index.duplicated(keep="last")].sort_index()
    logger.info(f"{scheme_code}: loaded {len(series):,} NAV observations")
    return series


# ----------------------------------------------------------------
# Trend exploration
# ----------------------------------------------------------------
def explore_trend(
    series: pd.Series,
    horizon_days: int = MAX_HORIZON_DAYS,
    interval_width: float = DEFAULT_INTERVAL_WIDTH,
) -> TrendResult:
    """Fit Prophet on `series`, then extend its trend `horizon_days` as a scenario.

    Yearly seasonality is enabled; weekly and
    daily seasonality are disabled because NAV is published on trading days
    only, so an artificial weekday cycle would be misleading.

    Args:
        series: NAV series indexed by pd.Timestamp.
        horizon_days: Number of future calendar days in the scenario band.
        interval_width: Width of the uncertainty interval (0.80 = 80% band).

    Returns:
        A populated TrendResult.

    Raises:
        ValueError: If the series has fewer than MIN_HISTORY_DAYS points.
    """
    if len(series) < MIN_HISTORY_DAYS:
        raise ValueError(
            f"Need >= {MIN_HISTORY_DAYS} observations to fit a trend, "
            f"got {len(series)} for '{series.name}'"
        )

    # Imported lazily — Prophet import is slow (~1s) and not always needed.
    from prophet import Prophet

    frame = pd.DataFrame({"ds": series.index, "y": series.to_numpy()})

    model = Prophet(
        interval_width=interval_width,
        yearly_seasonality=True,
        weekly_seasonality=False,
        daily_seasonality=False,
    )
    model.fit(frame)

    future = model.make_future_dataframe(periods=horizon_days, freq="D")
    forecast = model.predict(future)

    # Keep only the future horizon (drop in-sample fitted rows).
    last_actual = series.index.max()
    future_only = (
        forecast.loc[
            forecast["ds"] > last_actual,
            ["ds", "yhat", "yhat_lower", "yhat_upper"],
        ]
        .reset_index(drop=True)
    )
    fitted = forecast.loc[forecast["ds"] <= last_actual, ["ds", "trend", "yhat"]].reset_index(
        drop=True
    )

    logger.info(
        f"{series.name}: trend scenario {len(future_only)} days "
        f"({interval_width:.0%} band), last actual {last_actual.date()}"
    )
    return TrendResult(
        scheme_code=str(series.name),
        history=series,
        forecast=future_only,
        interval_width=interval_width,
        fitted=fitted,
    )


# ----------------------------------------------------------------
# CLI helpers
# ----------------------------------------------------------------
def _print_horizon_table(result: TrendResult) -> None:
    """Log the trend scenario at each standard horizon."""
    last_nav = float(result.history.iloc[-1])
    logger.info("")
    logger.info(
        f"{result.scheme_code} — last actual NAV {last_nav:.4f} "
        f"on {result.history.index.max().date()} "
        f"({result.interval_width:.0%} band)"
    )
    logger.info(f"{'Horizon':<9} {'Date':<12} {'Trend':>12} {'Lower':>12} {'Upper':>12} {'Δ%':>8}")
    logger.info("-" * 68)
    for days in TREND_HORIZONS:
        p = result.at_horizon(days)
        change = (p["yhat"] / last_nav - 1) * 100
        logger.info(
            f"{f'+{days}d':<9} {str(pd.Timestamp(p['date']).date()):<12} "
            f"{p['yhat']:>12.4f} {p['yhat_lower']:>12.4f} {p['yhat_upper']:>12.4f} "
            f"{change:>7.2f}%"
        )
    logger.info("")


def _save_trend(result: TrendResult) -> Path:
    """Persist the trend scenario to data/processed as parquet."""
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    out = DATA_PROCESSED / f"trend_{result.scheme_code.replace('.', '_')}.parquet"
    df = result.forecast.copy()
    df.insert(0, "scheme_code", result.scheme_code)
    df["interval_width"] = result.interval_width
    df.to_parquet(out, index=False)
    logger.info(f"Saved trend scenario -> {out.name}")
    return out


# ----------------------------------------------------------------
# Main
# ----------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Explore a fund's NAV trend with Prophet")
    parser.add_argument(
        "--fund-code", default="NIFTYBEES.NS",
        help="Fund ticker to explore (default: NIFTYBEES.NS)",
    )
    parser.add_argument(
        "--horizon", type=int, default=MAX_HORIZON_DAYS,
        help=f"Scenario days ahead (default: {MAX_HORIZON_DAYS})",
    )
    parser.add_argument(
        "--interval-width", type=float, default=DEFAULT_INTERVAL_WIDTH,
        help=f"Uncertainty interval width 0-1 (default: {DEFAULT_INTERVAL_WIDTH})",
    )
    parser.add_argument(
        "--list", action="store_true", help="List funds with enough history and exit",
    )
    parser.add_argument(
        "--save", action="store_true", help="Save the trend scenario to data/processed parquet",
    )
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info("NAV TREND — START")
    logger.info("=" * 60)

    conn = get_connection()
    try:
        if args.list:
            for f in list_trend_funds(conn):
                logger.info(f"  {f.scheme_code:<16} {f.fund_name:<40} {f.n_obs:>6,} obs")
            return

        series = load_nav_series(conn, args.fund_code)
        result = explore_trend(
            series,
            horizon_days=args.horizon,
            interval_width=args.interval_width,
        )
        _print_horizon_table(result)
        if args.save:
            _save_trend(result)

    except Exception as e:
        logger.error(f"Trend fit failed: {e}")
        raise
    finally:
        conn.close()

    logger.info("=" * 60)
    logger.info("NAV TREND — COMPLETE")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
