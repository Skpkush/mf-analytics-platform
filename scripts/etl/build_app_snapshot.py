"""
================================================================
ETL: Build the app's offline data snapshot
================================================================
Writes small parquet files to data/app/ so the Streamlit app keeps
working when its hosted Postgres database is unavailable. Metrics use
the same functions that fill Fact_Returns, and the labels mirror
vw_fund_performance and vw_risk_summary.

Outputs:
    data/app/nav_series.parquet         16 tickers, bad ticks removed
    data/app/fund_performance.parquet   16 tickers with metrics + risk tier
    data/app/fund_directory.parquet     every listed scheme + ticker

Usage:
    python scripts/etl/build_app_snapshot.py
================================================================
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analytics.metrics_market import BENCHMARK_CODE, compute_alpha, compute_beta  # noqa: E402
from scripts.analytics.metrics_returns import compute_returns_for_fund  # noqa: E402
from scripts.analytics.metrics_risk import compute_risk_for_fund  # noqa: E402
from scripts.analytics.metrics_risk_adjusted import compute_risk_adjusted_for_fund  # noqa: E402

YAHOO_FILE = PROJECT_ROOT / "data" / "processed" / "nav_yahoo_clean_20260529.parquet"
AMFI_FILE = PROJECT_ROOT / "data" / "processed" / "nav_amfi_clean_20260529.parquet"
OUTPUT_DIR = PROJECT_ROOT / "data" / "app"

ETF_ASSET_CLASS = {"GOLDBEES.NS": "Gold", "LIQUIDBEES.NS": "Liquid"}
DEFAULT_ETF_ASSET_CLASS = "Equity"
ETF_AMC = {
    "BANKBEES": "Nippon India", "GOLDBEES": "Nippon India", "JUNIORBEES": "Nippon India",
    "LIQUIDBEES": "Nippon India", "NIFTYBEES": "Nippon India", "HDFCNIFTY": "HDFC",
    "ICICIB22": "ICICI Prudential", "MON100": "Motilal Oswal", "MONIFTY500": "Motilal Oswal",
    "SETFNIF50": "SBI", "SETFNIFBK": "SBI",
}
BAD_TICK_MOVE = 0.50  # A one-day move this large is a candidate bad print.
MAX_BAD_RUN = 5  # Trading days a bad print may last before it counts as a real move.
RISK_TIER_LIMITS: tuple[tuple[float, str], ...] = (
    (5, "Very Low"), (10, "Low"), (18, "Medium"), (30, "High"),
)

logger = logging.getLogger("build_app_snapshot")


def drop_bad_ticks(nav: pd.DataFrame) -> pd.DataFrame:
    """Remove short price runs that a jump opens and an opposite jump closes.

    Example: MON100.NS printed near 10 on 2021-06-17 and 18 between closes near
    100, which created a false -90% drawdown. Lasting moves are kept.

    Args:
        nav: Rows with ticker, date and nav columns.

    Returns:
        The same rows without bad ticks, sorted by ticker and date.
    """
    df = nav.sort_values(["ticker", "date"]).reset_index(drop=True)
    drop: list[int] = []
    for _, grp in df.groupby("ticker"):
        move = grp["nav"].pct_change()
        jumps = grp.index[move.abs() > BAD_TICK_MOVE].tolist()
        for first, second in zip(jumps, jumps[1:]):
            if move[first] * move[second] < 0 and second - first <= MAX_BAD_RUN:
                drop.extend(range(first, second))
    for row in df.loc[drop].itertuples():
        logger.info("Dropped bad tick: %s on %s (nav %s)", row.ticker, row.date.date(), row.nav)
    return df.drop(index=drop).reset_index(drop=True)


def risk_tier(volatility: float | None) -> str | None:
    """Map 1Y volatility to the tier used by vw_risk_summary.

    Args:
        volatility: Annualised 1Y volatility in percent.

    Returns:
        Tier label, or None when volatility is missing.
    """
    if volatility is None:
        return None
    for limit, label in RISK_TIER_LIMITS:
        if volatility < limit:
            return label
    return "Very High"


def split_category(raw: str) -> tuple[str, str | None]:
    """Split an AMFI category into asset class and sub-category.

    Args:
        raw: e.g. 'Open Ended Schemes(Debt Scheme - Gilt Fund)'.

    Returns:
        (asset class, sub-category).
    """
    match = re.search(r"\((.+)\)", raw or "")
    inner = match.group(1) if match else raw or "Other"
    parts = [part.strip() for part in inner.split(" - ", 1)]
    return parts[0], parts[1] if len(parts) > 1 else None


def plan_option(name: str) -> tuple[str, str | None]:
    """Parse plan and option from a scheme name.

    Args:
        name: AMFI scheme name.

    Returns:
        (plan type, option type).
    """
    low = name.lower()
    plan = "Direct" if "direct" in low else "Regular"
    if re.search(r"idcw|dividend", low):
        return plan, "IDCW"
    return plan, "Growth" if "growth" in low else None


def build_performance(yahoo: pd.DataFrame) -> pd.DataFrame:
    """Compute metrics for every ticker with the repo's metric functions.

    Args:
        yahoo: Clean Yahoo NAV rows.

    Returns:
        One row per ticker with performance, risk and label columns.
    """
    series = {
        code: grp.set_index("date")["nav"].astype(float).sort_index().rename(code)
        for code, grp in yahoo.groupby("ticker")
    }
    names = yahoo.drop_duplicates("ticker").set_index("ticker")
    bench = series[BENCHMARK_CODE]
    _, bench_returns = compute_returns_for_fund(bench)

    rows: list[dict[str, object]] = []
    for code, nav in series.items():
        as_of, returns = compute_returns_for_fund(nav)
        _, risk = compute_risk_for_fund(nav)
        beta = compute_beta(nav, bench)
        alpha = compute_alpha(
            returns["cagr_1y"], returns["cagr_3y"], returns["cagr_5y"],
            bench_returns["cagr_1y"], bench_returns["cagr_3y"], bench_returns["cagr_5y"],
            beta,
        )
        adjusted = compute_risk_adjusted_for_fund(nav, returns["cagr_1y"], beta)
        is_benchmark = names.at[code, "source"] == "yahoo_benchmark"
        amc = "NSE/BSE" if is_benchmark else ETF_AMC[code.removesuffix(".NS")]
        rows.append({
            "scheme_code": code,
            "fund_name": names.at[code, "name"],
            "base_fund_name": names.at[code, "name"],
            "source": names.at[code, "source"],
            "is_benchmark": bool(is_benchmark),
            "amc_name": amc,
            "amc_short_name": amc,
            "asset_class": "Index" if is_benchmark else ETF_ASSET_CLASS.get(code, DEFAULT_ETF_ASSET_CLASS),
            "sub_category": "Benchmark index" if is_benchmark else "ETF",
            "as_of_date": as_of.date(),
            **returns,
            **risk,
            **adjusted,
            "alpha": alpha,
            "beta": beta,
            "risk_tier": risk_tier(risk["std_dev_1y"]),
        })
    return pd.DataFrame(rows).sort_values("fund_name").reset_index(drop=True)


def build_directory(amfi: pd.DataFrame, yahoo: pd.DataFrame, perf: pd.DataFrame) -> pd.DataFrame:
    """Build the Fund Explorer directory for all listed schemes and tickers.

    Args:
        amfi: Clean AMFI snapshot rows.
        yahoo: Clean Yahoo NAV rows.
        perf: Output of `build_performance`.

    Returns:
        One row per scheme or ticker.
    """
    split = amfi["category"].map(split_category)
    plans = amfi["name"].map(plan_option)
    schemes = pd.DataFrame({
        "scheme_code": amfi["ticker"].astype(str),
        "fund_name": amfi["name"],
        "base_fund_name": amfi["name"],
        "plan_type": plans.str[0],
        "option_type": plans.str[1],
        "source": "amfi",
        "is_benchmark": False,
        "amc": amfi["amc"].str.replace(" Mutual Fund", "", regex=False),
        "asset_class": split.str[0],
        "sub_category": split.str[1],
        "latest_nav": amfi["nav"],
        "latest_nav_date": amfi["date"].dt.date,
        "n_obs": 1,
    })
    last = yahoo.sort_values("date").groupby("ticker").agg(
        latest_nav=("nav", "last"), latest_nav_date=("date", "last"), n_obs=("nav", "size"),
    )
    tickers = perf[["scheme_code", "fund_name", "base_fund_name", "source", "is_benchmark",
                    "asset_class", "sub_category"]].copy()
    tickers["amc"] = perf["amc_short_name"]
    tickers["plan_type"] = "ETF"
    tickers["option_type"] = None
    tickers = tickers.join(last, on="scheme_code")
    tickers["latest_nav_date"] = pd.to_datetime(tickers["latest_nav_date"]).dt.date
    return pd.concat([schemes, tickers[schemes.columns]], ignore_index=True)


def main() -> None:
    """Build and write the snapshot files."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s", force=True
    )
    try:
        yahoo = pd.read_parquet(YAHOO_FILE)
        amfi = pd.read_parquet(AMFI_FILE)
    except OSError as exc:
        logger.error("Could not read clean NAV data: %s", exc)
        raise SystemExit(1) from exc

    yahoo = drop_bad_ticks(yahoo)
    perf = build_performance(yahoo)
    directory = build_directory(amfi, yahoo, perf)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    yahoo[["ticker", "name", "source", "date", "nav"]].to_parquet(
        OUTPUT_DIR / "nav_series.parquet", index=False
    )
    perf.to_parquet(OUTPUT_DIR / "fund_performance.parquet", index=False)
    directory.to_parquet(OUTPUT_DIR / "fund_directory.parquet", index=False)
    logger.info("Wrote %s performance rows, %s directory rows", len(perf), len(directory))


if __name__ == "__main__":
    main()
