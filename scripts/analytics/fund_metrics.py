"""
================================================================
Analytics: One definition of every fund metric (Task 2.5)
================================================================
Every script and the app should take its metrics from here.

Rules that apply to all metrics:
- NAVs are the adjusted NAVs from scripts/transformation/adjust_nav.py.
- Only Nifty 50 trading days count, so weekend NAVs don't change a result.
- A daily return compares a NAV with the fund's previous NAV.
- Returns, volatility, drawdown and alpha are decimals (0.1489 = 14.89%).
- Volatility, Sharpe and Sortino cover 1 year. Beta and alpha cover 3 years.
- Too little history gives an empty value, never a guess.

Sharpe and Sortino are empty for liquid, overnight and money market funds.
Their returns barely vary, so dividing by that variation gives huge numbers
that say nothing about skill.
================================================================
"""

from __future__ import annotations

import logging
import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analytics.risk_free_rate import load_rates, rate_on  # noqa: E402

DATA_RAW = PROJECT_ROOT / "data" / "raw"
BENCHMARK_PATTERN = "yahoo_benchmark_*.parquet"
BENCHMARK_TICKER = "^NSEI"

TRADING_DAYS = 252
DAYS_PER_YEAR = 365.25
MIN_RETURNS = {1: 200, 3: 550, 5: 1_000}  # Fewer daily returns than this gives no result.
MAX_START_GAP = pd.Timedelta(days=30)  # Furthest the first NAV may be from the exact start.
LIVE_WITHIN = pd.Timedelta(days=10)  # A live fund has a NAV this close to the as-of date.
LISTED_LIVE_WITHIN = pd.Timedelta(days=15)  # For the count of live schemes in AMFI's list.
RISK_YEARS = 1  # Window for volatility, Sharpe and Sortino.
MARKET_YEARS = 3  # Window for beta and alpha, the same as the shortlist's lookback.
MIN_COVERAGE = 0.95
MIN_STD = 1e-10  # Below this, returns are constant apart from rounding.

UNRESOLVED_FLAGS = ("needs_review", "exclude_reviewed")
CASH_PATTERN = r"liquid|overnight|money market"
ETF_PATTERN = r"\bETFs?\b"
# "Dividend Yield" is a kind of equity fund, not a payout option. Unclaimed plans only hold
# money that investors have not collected, so nobody can choose them.
NOT_GROWTH_PATTERN = (
    r"idcw|dividend(?!\s+yield)|bonus|payout|reinvest|income distribution|segregated|unclaimed"
)

logger = logging.getLogger("fund_metrics")


def latest_file(folder: Path, pattern: str) -> Path:
    """Find the matching file with the latest YYYYMMDD date in its name.

    Args:
        folder: Folder to search.
        pattern: File pattern such as 'yahoo_benchmark_*.parquet'.

    Returns:
        Path of the latest file.

    Raises:
        FileNotFoundError: If no dated file matches.
    """
    dated = [
        (match.group(1), path)
        for path in folder.glob(pattern)
        if (match := re.search(r"_(\d{8})\.", path.name))
    ]
    if not dated:
        raise FileNotFoundError(f"No dated file matches {pattern} in {folder}.")
    return max(dated)[1]


def load_benchmark(benchmark_file: Path | None = None) -> pd.Series:
    """Load Nifty 50 closing levels. Its dates are the market calendar.

    Args:
        benchmark_file: Yahoo benchmark parquet. Defaults to the latest one.

    Returns:
        Closing level per trading day, oldest first.

    Raises:
        OSError: If the file can't be read.
    """
    path = benchmark_file or latest_file(DATA_RAW, BENCHMARK_PATTERN)
    try:
        rows = pd.read_parquet(path, columns=["date", "ticker", "close"])
    except OSError:
        logger.exception("Could not read %s", path)
        raise
    rows = rows[(rows["ticker"] == BENCHMARK_TICKER) & rows["close"].notna()]
    dates = pd.DatetimeIndex(rows["date"]).tz_localize(None).normalize()
    return pd.Series(rows["close"].to_numpy(), index=dates, name=BENCHMARK_TICKER).sort_index()


@lru_cache(maxsize=1)
def _saved_benchmark() -> pd.Series:
    """Load the benchmark once per run."""
    return load_benchmark()


@lru_cache(maxsize=1)
def _saved_rates() -> pd.DataFrame:
    """Load the risk-free rates once per run."""
    return load_rates()


def risk_free_rates(dates: pd.DatetimeIndex) -> pd.Series:
    """Look up the RBI repo rate in force on each date.

    Args:
        dates: Dates to look up.

    Returns:
        Yearly rates as decimals, indexed by `dates`.
    """
    return rate_on(pd.Series(dates, index=dates), _saved_rates())


def average_risk_free_rate(dates: pd.DatetimeIndex) -> float:
    """Average the yearly risk-free rate over some trading days.

    Args:
        dates: Trading days.

    Returns:
        Yearly rate as a decimal.
    """
    return float(risk_free_rates(dates).mean())


def yearly_volatility(returns: pd.DataFrame | pd.Series) -> pd.Series | float:
    """Calculate the standard deviation of daily returns x sqrt(252).

    Args:
        returns: Daily returns.

    Returns:
        Yearly volatility as a decimal, per column for a frame.
    """
    return returns.std() * np.sqrt(TRADING_DAYS)


def max_drawdown(prices: pd.DataFrame | pd.Series) -> pd.Series | float:
    """Find the worst fall from an earlier peak.

    Args:
        prices: Price series, or a frame with one column per fund.

    Returns:
        Zero or a negative decimal, per column for a frame.
    """
    return (prices / prices.cummax() - 1).min()


def daily_returns(panel: pd.DataFrame) -> pd.DataFrame:
    """Compare each NAV with the fund's previous NAV.

    Args:
        panel: Adjusted NAVs, one row per trading day and one column per fund.

    Returns:
        Daily returns, empty on days without a NAV.
    """
    return panel / panel.ffill().shift() - 1


def sharpe_ratio(excess: pd.DataFrame) -> pd.Series:
    """Calculate mean daily excess return / its standard deviation x sqrt(252).

    Args:
        excess: Daily returns minus the daily risk-free rate.

    Returns:
        Yearly Sharpe ratio per fund.
    """
    spread = excess.std()
    return excess.mean() / spread.where(spread > MIN_STD) * np.sqrt(TRADING_DAYS)


def sortino_ratio(excess: pd.DataFrame) -> pd.Series:
    """Calculate mean excess x 252 / yearly downside deviation.

    The downside deviation averages over all days, with gains counted as zero.

    Args:
        excess: Daily returns minus the daily risk-free rate.

    Returns:
        Yearly Sortino ratio per fund.
    """
    downside = np.sqrt((excess.clip(upper=0) ** 2).mean()) * np.sqrt(TRADING_DAYS)
    return excess.mean() * TRADING_DAYS / downside.where(downside > MIN_STD)


def beta(returns: pd.DataFrame, benchmark_returns: pd.Series) -> pd.Series:
    """Calculate the OLS slope of fund returns on benchmark returns.

    Args:
        returns: Daily fund returns.
        benchmark_returns: Daily benchmark returns with the same index.

    Returns:
        Beta per fund, using only days where both have a return.
    """
    both = returns.notna().mul(benchmark_returns.notna(), axis=0)
    market = both.mul(0.0).where(both).add(benchmark_returns, axis=0)
    market = market - market.mean()
    fund = returns.where(both)
    return ((fund - fund.mean()) * market).sum() / (market**2).sum()


def _window_ends(panel: pd.DataFrame, years: int) -> pd.DataFrame:
    """Find each fund's first and last NAV for a window that ends on the last row.

    The first NAV is the last one on or before the exact start. If there is
    none, the first one soon after is used.

    Args:
        panel: Adjusted NAVs, one column per fund.
        years: Window length.

    Returns:
        start_date, start_nav, end_date and end_nav per fund. Empty when no
        NAV is close enough.
    """
    as_of = panel.index[-1]
    target = as_of - pd.DateOffset(years=years)
    before = panel[(panel.index <= target) & (panel.index >= target - MAX_START_GAP)]
    after = panel[(panel.index > target) & (panel.index <= target + MAX_START_GAP)]
    recent = panel[panel.index >= as_of - LIVE_WITHIN]
    empty = pd.Series(pd.NaT, index=panel.columns, dtype="datetime64[ns]")

    def find(rows: pd.DataFrame, last: bool) -> pd.Series:
        has = rows.columns[rows.notna().any()]
        if has.empty:
            return empty.copy()
        found = rows[has].notna()
        dates = found[::-1].idxmax() if last else found.idxmax()
        return dates.reindex(panel.columns)

    ends = pd.DataFrame({
        "start_date": find(before, True).fillna(find(after, False)),
        "end_date": find(recent, True),
    })
    values = panel.to_numpy()
    columns = np.arange(len(panel.columns))
    for side in ("start", "end"):
        rows = panel.index.get_indexer(ends[f"{side}_date"])
        ends[f"{side}_nav"] = np.where(rows >= 0, values[rows, columns], np.nan)
    return ends


def yearly_growth(
    start: pd.Series | float, end: pd.Series | float, days: pd.Series | float
) -> pd.Series | float:
    """Calculate CAGR as (end / start) ^ (365.25 / days) - 1.

    Args:
        start: First value.
        end: Last value.
        days: Calendar days between them.

    Returns:
        Yearly growth as a decimal.
    """
    return (end / start) ** (DAYS_PER_YEAR / days) - 1


def calculate_metrics(
    panel: pd.DataFrame, benchmark: pd.Series, annual_rate: pd.Series
) -> pd.DataFrame:
    """Calculate every metric for every fund, as of the last row.

    Args:
        panel: Adjusted NAVs, one row per benchmark day and one column per fund.
        benchmark: Benchmark levels with the same index.
        annual_rate: Risk-free rate per year as a decimal, with the same index.

    Returns:
        One row per fund.

    Raises:
        ValueError: If the three inputs don't share the same dates.
    """
    if not (panel.index.equals(benchmark.index) and panel.index.equals(annual_rate.index)):
        raise ValueError("NAVs, benchmark and risk-free rates must have the same dates.")
    returns = daily_returns(panel)
    as_of = panel.index[-1]
    out = pd.DataFrame(index=panel.columns)

    ends = {years: _window_ends(panel, years) for years in MIN_RETURNS}
    enough = {}
    for years, minimum in MIN_RETURNS.items():
        window = ends[years]
        inside = returns.index > as_of - pd.DateOffset(years=years)
        enough[years] = (
            (returns[inside].count() >= minimum)
            & window["start_nav"].notna()
            & window["end_nav"].notna()
        )
        days = (window["end_date"] - window["start_date"]).dt.days
        growth = yearly_growth(window["start_nav"], window["end_nav"], days)
        out[f"return_{years}y"] = (window["end_nav"] / window["start_nav"] - 1).where(enough[years])
        out[f"cagr_{years}y"] = growth.where(enough[years])

    risk_days = returns.index > as_of - pd.DateOffset(years=RISK_YEARS)
    risk = returns[risk_days]
    excess = risk.sub(annual_rate[risk_days] / TRADING_DAYS, axis=0)
    out[f"volatility_{RISK_YEARS}y"] = yearly_volatility(risk)
    out["sharpe"] = sharpe_ratio(excess)
    out["sortino"] = sortino_ratio(excess)
    columns = [f"volatility_{RISK_YEARS}y", "sharpe", "sortino"]
    out[columns] = out[columns].where(enough[RISK_YEARS], axis=0)

    # Nifty and the risk-free rate use each fund's own start and end dates.
    market = ends[MARKET_YEARS]
    market_days = returns.index > as_of - pd.DateOffset(years=MARKET_YEARS)
    # Skip days after a gap, when the fund's return covers more days than Nifty's.
    adjacent = returns.where(panel.shift().notna())
    slope = beta(adjacent[market_days], benchmark.pct_change()[market_days])
    days = (market["end_date"] - market["start_date"]).dt.days
    nifty = yearly_growth(
        pd.Series(benchmark.reindex(market["start_date"]).to_numpy(), index=out.index),
        pd.Series(benchmark.reindex(market["end_date"]).to_numpy(), index=out.index),
        days,
    )
    total = np.append(0.0, annual_rate.cumsum().to_numpy())
    first = panel.index.get_indexer(market["start_date"])
    last = panel.index.get_indexer(market["end_date"])
    held = np.where((first >= 0) & (last > first), last - first, np.nan)
    rate = pd.Series((total[last + 1] - total[first + 1]) / held, index=out.index)
    out["beta"] = slope.where(enough[MARKET_YEARS])
    out["alpha"] = out[f"cagr_{MARKET_YEARS}y"] - (rate + out["beta"] * (nifty - rate))

    for years in (1, 3):
        rows = panel.index >= as_of - pd.DateOffset(years=years) - MAX_START_GAP
        window = panel[rows]
        # Keep only NAVs from the fund's own start date onwards.
        dates = window.index.to_numpy()[:, None]
        started = dates >= ends[years]["start_date"].to_numpy()[None, :]
        fall = max_drawdown(window.where(started))
        out[f"max_drawdown_{years}y"] = fall.where(enough[years])
    return out


def is_growth_or_etf(names: pd.Series, categories: pd.Series) -> pd.Series:
    """Say which schemes reinvest their income, so NAV growth is the full return.

    Args:
        names: AMFI scheme names.
        categories: AMFI categories with the same index.

    Returns:
        True for growth plans and ETFs.
    """
    pays_out = names.str.contains(NOT_GROWTH_PATTERN, case=False, regex=True)
    growth = names.str.contains("growth", case=False)
    etf = categories.str.contains(ETF_PATTERN, case=False, regex=True)
    return (growth | etf) & ~pays_out


def is_cash_fund(names: pd.Series, categories: pd.Series) -> pd.Series:
    """Say which schemes are liquid, overnight or money market funds.

    Args:
        names: AMFI scheme names. Liquid ETFs can only be found by name.
        categories: AMFI categories with the same index.

    Returns:
        True for cash-like funds.
    """
    return names.str.contains(CASH_PATTERN, case=False, regex=True) | categories.str.contains(
        CASH_PATTERN, case=False, regex=True
    )


def build_fund_metrics(
    adjusted: pd.DataFrame, funds: pd.DataFrame, benchmark: pd.Series, annual_rate: pd.Series
) -> pd.DataFrame:
    """Calculate metrics for every scheme and say which ones can be compared.

    Args:
        adjusted: Output of `adjust_nav.adjust` (scheme_code, date, nav_adj, quality_flag).
        funds: scheme_name and category, indexed by scheme_code.
        benchmark: Output of `load_benchmark`.
        annual_rate: Risk-free rate on each benchmark day, as a decimal per year.

    Returns:
        One row per scheme, with as_of_date, the metrics, coverage_1y,
        is_metric_eligible and the first reason a scheme is not eligible.
    """
    as_of = min(benchmark.index[-1], adjusted["date"].max())
    benchmark = benchmark[:as_of]
    usable = adjusted[adjusted["nav_adj"].notna() & (adjusted["date"] <= as_of)]
    last_nav = usable.groupby("scheme_code")["date"].max()
    live = last_nav.index[last_nav >= as_of - LIVE_WITHIN]
    on_calendar = usable[
        usable["scheme_code"].isin(live) & usable["date"].isin(benchmark.index)
    ]
    panel = on_calendar.pivot(index="date", columns="scheme_code", values="nav_adj")
    panel = panel.reindex(benchmark.index)

    out = calculate_metrics(panel, benchmark, annual_rate.reindex(benchmark.index))
    year = panel.index > as_of - pd.DateOffset(years=1)
    out["coverage_1y"] = panel[year].notna().mean()
    out = out.reindex(funds.index)
    cash = is_cash_fund(funds["scheme_name"], funds["category"])
    out.loc[cash, ["sharpe", "sortino"]] = np.nan

    unresolved = adjusted.loc[
        adjusted["quality_flag"].isin(UNRESOLVED_FLAGS), "scheme_code"
    ].unique()
    reasons = {
        "not live": ~funds.index.isin(live),
        "not a growth plan or ETF": ~is_growth_or_etf(funds["scheme_name"], funds["category"]),
        "less than 95% of days in the last year": ~(out["coverage_1y"] >= MIN_COVERAGE),
        "unresolved large move": funds.index.isin(unresolved),
    }
    out["ineligible_reason"] = np.select(
        [np.asarray(failed) for failed in reasons.values()], list(reasons), ""
    )
    out["is_metric_eligible"] = out["ineligible_reason"] == ""
    out.insert(0, "as_of_date", as_of)
    return out


def metrics_for_fund(
    nav: pd.Series, benchmark: pd.Series | None = None, as_of: pd.Timestamp | None = None
) -> tuple[pd.Timestamp, dict[str, float | None]]:
    """Calculate one fund's metrics in the form the database and app data use.

    Those store returns, volatility, drawdown and alpha as percentages, so this
    is the only place that converts decimals to percentages.

    Args:
        nav: Adjusted NAVs indexed by date.
        benchmark: Nifty 50 levels. Defaults to the latest saved file.
        as_of: Last date to use. Defaults to the fund's last NAV.

    Returns:
        (last Nifty 50 day used, metrics by name). Missing values are None.
        Sharpe and Sortino still need blanking for cash funds.
    """
    benchmark = _saved_benchmark() if benchmark is None else benchmark.dropna().sort_index()
    end = nav.index.max() if as_of is None else as_of
    benchmark = benchmark[benchmark.index <= end]
    names = [f"{kind}_{years}y" for years in MIN_RETURNS for kind in ("return", "cagr")]
    names += [f"volatility_{RISK_YEARS}y", f"max_drawdown_{MARKET_YEARS}y", "alpha"]
    ratios = ["sharpe", "sortino", "beta"]
    if benchmark.empty:
        return end, {name: None for name in names + ratios}
    panel = nav[nav > 0].reindex(benchmark.index).to_frame("fund")
    row = calculate_metrics(panel, benchmark, risk_free_rates(benchmark.index)).loc["fund"]
    values = {name: row[name] * 100 for name in names} | {name: row[name] for name in ratios}
    return benchmark.index[-1], {
        name: None if pd.isna(value) else round(float(value), 4) for name, value in values.items()
    }
