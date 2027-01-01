"""Compare dbt's metrics with build_marts.py on made-up funds with awkward histories.

Real funds never use some rules today. For example, no fund is ruled out for an
unresolved large move. Skipped when dbt is not installed.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from scripts.analysis.check_dbt_parity import METRICS, Comparison, compare
from scripts.etl.build_marts import build_fct_fund_metrics, combine_navs, fund_key
from scripts.transformation.adjust_nav import adjust, drop_bad_ticks
from tests.dbt_helpers import Project, find_dbt

pytestmark = pytest.mark.skipif(find_dbt() is None, reason="dbt is not installed")

FUNDS = 160
SEED = 5
FIRST = pd.Timestamp("2021-01-01")
LAST = pd.Timestamp("2026-05-27")
NIFTY = "^NSEI"
ETF = "TEST.NS"
NAMES = (
    "Fund {} - Growth", "Fund {} Liquid Fund - Growth", "Fund {} - IDCW",
    "Fund {} Dividend  Yield Fund - Growth", "Fund {} Dividend Yield Fund - Dividend",
    "Fund {} Nifty ETF", "Fund {} - Bonus Growth", "Fund {}",
    "Fund {} - Unclaimed Redemption Plan - Growth",
)
CATEGORIES = (
    "Open Ended Schemes(Equity Scheme - Large Cap Fund)",
    "Open Ended Schemes(Debt Scheme - Overnight Fund)",
    "Open Ended Schemes(Other Scheme - Gold ETF)",
    "Open Ended Schemes(Other Scheme - Other  ETFs)",
)


def _history(code: str, rng: np.random.Generator) -> pd.DataFrame:
    """Make one fund with a random start, end, gaps and price behaviour."""
    # Starts cluster around the edges of the 1, 3 and 5 year windows.
    edge = LAST - pd.DateOffset(years=int(rng.choice([1, 3, 5])))
    start = max(edge + pd.Timedelta(days=int(rng.integers(-45, 46))), FIRST)
    if rng.random() < 0.4:
        start = FIRST
    end = LAST + pd.Timedelta(days=int(rng.choice([4, 4, 4, 0, -9, -10, -11, -40])))
    every_day = rng.random() < 0.2
    dates = pd.date_range(start, end, freq="D" if every_day else "B")
    kind = rng.choice(["market", "market", "flat", "steady", "jumpy"])
    spread = {"market": 0.01, "flat": 0.0, "steady": 1e-6, "jumpy": 0.01}[kind]
    growth = {"market": 3e-4, "flat": 0.0, "steady": 2e-4, "jumpy": 3e-4}[kind]
    navs = 100 * np.cumprod(1 + rng.normal(growth, spread, len(dates)))
    if kind == "jumpy" and len(navs) > 50:
        navs[int(rng.integers(20, len(navs) - 10)):] *= rng.choice([0.1, 0.5, 0.7, 3.3])
    keep = rng.random(len(dates)) >= rng.choice([0, 0, 0.02, 0.05, 0.2])
    if rng.random() < 0.2 and len(dates) > 100:  # A long gap, sometimes over a window's start.
        gap = int(rng.integers(0, len(dates) - 60))
        keep[gap : gap + 45] = False
    return pd.DataFrame({
        "scheme_code": code, "scheme_name": f"Fund {code}", "scheme_type": "Test AMC",
        "date": dates[keep], "nav": navs[keep],
    })


def _prices(ticker: str, rng: np.random.Generator) -> pd.DataFrame:
    dates = pd.bdate_range(FIRST, LAST)
    dates = dates[rng.random(len(dates)) > 0.03]  # Market holidays.
    return pd.DataFrame({
        "ticker": ticker, "fund_name": f"Name of {ticker}",
        "date": dates.tz_localize("Asia/Kolkata"),
        "close": 1000 * np.cumprod(1 + rng.normal(4e-4, 0.009, len(dates))),
    })


def test_metrics_match_python_on_awkward_funds(tmp_path: Path) -> None:
    """Every metric, reason and latest price is the same as build_marts.py."""
    rng = np.random.default_rng(SEED)
    codes = [str(200_000 + number) for number in range(FUNDS)]
    history = pd.concat([_history(code, rng) for code in codes], ignore_index=True)
    last = history.groupby("scheme_code").tail(1)
    schemes = last.assign(
        scheme_name=[str(rng.choice(NAMES)).format(code) for code in last["scheme_code"]],
        scheme_type=rng.choice(CATEGORIES, len(last)),
        amc="Test AMC",
    )
    nifty, etf = _prices(NIFTY, rng), _prices(ETF, rng)
    etf.loc[100:101, "close"] /= 10  # A bad price that both sides must drop.

    project = Project(tmp_path)
    raw = project.data / "raw"
    schemes.to_parquet(raw / "amfi_nav_current_20260527.parquet")
    nifty.to_parquet(raw / "yahoo_benchmark_20260527.parquet")
    etf.to_parquet(raw / "yahoo_funds_20260527.parquet")
    nothing = pd.Series(dtype=object)
    done = project.build(history, nothing, target="int_fund_metrics")
    assert done.returncode == 0, done.stdout

    named = history.rename(columns={"scheme_type": "amc"}).assign(category="Equity")
    adjusted = adjust(named, nothing)[0]
    yahoo = pd.concat([etf.assign(source="yahoo_etf"), nifty.assign(source="yahoo_benchmark")])
    yahoo = yahoo.rename(columns={"fund_name": "name", "close": "nav"})
    yahoo["date"] = yahoo["date"].dt.tz_localize(None)
    yahoo = drop_bad_ticks(yahoo)
    funds = pd.concat([
        schemes.rename(columns={"scheme_type": "category"}),
        yahoo.drop_duplicates("ticker")
        .rename(columns={"ticker": "scheme_code", "name": "scheme_name"}).assign(category=""),
    ]).set_index("scheme_code")[["scheme_name", "category"]]
    newest = pd.concat([schemes.rename(columns={"scheme_code": "ticker"}), yahoo])
    latest = newest.sort_values("date").groupby("ticker").agg(
        latest_nav=("nav", "last"), latest_nav_date=("date", "last")
    )
    benchmark = yahoo[yahoo["ticker"] == NIFTY].set_index("date")["nav"]
    expected = build_fct_fund_metrics(combine_navs(adjusted, yahoo), funds, latest, benchmark)

    # The made-up funds must use every reason and every metric.
    assert set(expected["ineligible_reason"]) == {
        "", "not live", "not a growth plan or ETF", "less than 95% of days in the last year",
        "unresolved large move", "market price, not a NAV",
    }
    assert (expected[list(METRICS)].notna().sum() > 10).all()

    keys = pd.DataFrame({"scheme_code": funds.index, "fund_key": funds.index.map(fund_key)})
    columns = ", ".join(
        f"CASE WHEN NOT ISNAN({name}) THEN {name} END AS {name}" for name in METRICS
    )
    with duckdb.connect(str(project.database), read_only=True) as connection:
        connection.register("expected", expected)
        connection.register("keys", keys)
        copied = "ineligible_reason, is_metric_eligible, latest_nav, latest_nav_date"
        result = compare(connection, Comparison(
            "made-up funds",
            "SELECT scheme_code, ineligible_reason, is_metric_eligible, latest_nav, "
            f"latest_nav_date::DATE AS latest_nav_date, {columns} "
            "FROM expected JOIN keys USING (fund_key)",
            f"SELECT scheme_code, {copied}, {', '.join(METRICS)} "
            "FROM intermediate.int_fund_metrics JOIN intermediate.int_fund_list "
            "USING (scheme_code)",
            keys=("scheme_code",),
            close=METRICS,
        ))
    assert result.expected_rows == FUNDS + 2
    assert result.matches, result
