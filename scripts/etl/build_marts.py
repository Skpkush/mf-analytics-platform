"""Build the final tables in Python, as an independent check on dbt.

dbt makes the files in data/marts, which Power BI and the app read. This script
calculates the same tables a second way, and check_dbt_parity.py compares the two.

Returns, volatility, drawdown, alpha and Treynor are decimals (0.1489 is 14.89%).
Tables ending in `_demo` hold synthetic investor data.

Input:  data/processed/nav_adjusted.parquet (run adjust_nav.py first), the
        clean AMFI, Yahoo and transaction files, and the shortlist results
Output: one parquet file per table, in the folder you name. It refuses data/marts.

Usage:
    python scripts/etl/build_marts.py --output some/folder
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analytics.fund_metrics import (  # noqa: E402
    average_risk_free_rate,
    build_fund_metrics,
    is_cash_fund,
    latest_file,
    load_benchmark,
    risk_free_rates,
)
from scripts.analytics.metrics_risk_adjusted import compute_treynor  # noqa: E402
from scripts.etl.fund_labels import (  # noqa: E402
    DEFAULT_ETF_ASSET_CLASS,
    ETF_AMC,
    ETF_ASSET_CLASS,
    INDEX_OWNER,
    asset_group,
    base_fund_name,
    fund_key,
    fund_label,
    plan_group,
    plan_option,
    risk_tier,
    sector,
    short_fund_name,
    split_category,
)
from scripts.etl.synthetic_investors import synthetic_investors  # noqa: E402
from scripts.transformation.adjust_nav import drop_bad_ticks  # noqa: E402

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SHORTLIST_DIR = PROJECT_ROOT / "docs" / "analysis" / "moderate_risk"
PUBLISHED_DIR = PROJECT_ROOT / "data" / "marts"  # Written by dbt only.

DATE_START, DATE_END = "2015-01-01", "2030-12-31"
FINANCIAL_YEAR_START_MONTH = 4
BENCHMARK_SOURCE = "yahoo_benchmark"
GARBLED_APOSTROPHE = "\u00e2\u0080\u0099"
YAHOO_REASON = "market price, not a NAV"
MIN_UNITS = 0.0001
ROLES = {
    "Conservative Hybrid": "Stabiliser",
    "Multi Asset": "Diversifier",
    "Balanced Advantage": "Equity flex",
    "Equity Savings": "Stabiliser",
    "Corporate Bond": "Debt anchor",
    "Banking & PSU": "Debt anchor",
    "Short Duration": "Debt anchor",
}
APPROACHES = {
    "shortlist": "This shortlist",
    "peer": "Similar funds",
    "chaser": "Top 5 by last year's return",
    "random": "Random valid baskets",
}
DECEMBER = 12
MIN_PHASE_MONTHS = 36
NIFTY_50 = "^NSEI"
# Key in the summary's funnel section -> label shown in the report.
SCREENING_STEPS = {
    "direct_growth_schemes": "In suitable categories",
    "full_3y_history": "With 3 clean years",
    "passed_risk_gate": "Passed the risk limits",
    "shortlisted": "Shortlisted",
}

logger = logging.getLogger("build_marts")


def date_key(dates: pd.Series) -> pd.Series:
    """Turn dates into YYYYMMDD whole numbers."""
    return dates.dt.year * 10_000 + dates.dt.month * 100 + dates.dt.day


def build_dim_date() -> pd.DataFrame:
    """List every day, with calendar and Indian financial year labels."""
    dates = pd.Series(pd.date_range(DATE_START, DATE_END, freq="D"))
    ends_in = dates.dt.year + (dates.dt.month >= FINANCIAL_YEAR_START_MONTH)
    quarter = (dates.dt.month - FINANCIAL_YEAR_START_MONTH) % 12 // 3 + 1
    short_year = (ends_in % 100).astype(str).str.zfill(2)
    return pd.DataFrame({
        "date_key": date_key(dates),
        "full_date": dates,
        "month_start": dates.dt.to_period("M").dt.start_time,
        "month_label": dates.dt.strftime("%b %Y"),
        "year": dates.dt.year,
        "financial_year": "FY" + (ends_in - 1).astype(str) + "-" + short_year,
        "financial_quarter": "Q" + quarter.astype(str) + "FY" + short_year,
    })


def build_dim_fund(amfi: pd.DataFrame, yahoo: pd.DataFrame) -> pd.DataFrame:
    """Describe every listed scheme, ETF and index.

    Args:
        amfi: Clean AMFI list, one row per scheme.
        yahoo: Clean Yahoo prices.

    Returns:
        One row per scheme_code.
    """
    split = amfi["category"].map(split_category)
    plans = amfi["name"].map(plan_option)
    schemes = pd.DataFrame({
        "scheme_code": amfi["ticker"].astype(str),
        "fund_name": amfi["name"],
        "base_fund_name": amfi["name"].map(base_fund_name),
        "amc_name": amfi["amc"],
        "amc_short_name": amfi["amc"].str.replace(" Mutual Fund", "", regex=False),
        "asset_class": split.str[0],
        # AMFI sends the apostrophe in "Children's Fund" as three garbled characters.
        "sub_category": split.str[1].str.replace(GARBLED_APOSTROPHE, "'", regex=False),
        "plan_type": plans.str[0],
        "option_type": plans.str[1],
        "source": "amfi",
        "is_benchmark": False,
        # The same rule as the live scheme count in docs/metrics.json.
        "is_live": amfi["date"] >= amfi["date"].max().to_period("M").start_time,
    })
    names = yahoo.drop_duplicates("ticker")
    index = names["source"] == BENCHMARK_SOURCE
    owner = names["ticker"].str.removesuffix(".NS").map(ETF_AMC).where(~index, INDEX_OWNER)
    classes = names["ticker"].map(ETF_ASSET_CLASS).fillna(DEFAULT_ETF_ASSET_CLASS)
    tickers = pd.DataFrame({
        "scheme_code": names["ticker"],
        "fund_name": names["name"],
        "base_fund_name": names["name"],
        "amc_name": (owner + " Mutual Fund").where(~index, INDEX_OWNER),
        "amc_short_name": owner,
        "asset_class": classes.where(~index, "Index"),
        "sub_category": np.where(index, "Benchmark index", "ETF"),
        "plan_type": "ETF",
        "option_type": None,
        "source": names["source"],
        "is_benchmark": index,
        "is_live": True,
    })
    out = pd.concat([schemes, tickers], ignore_index=True)
    out.insert(0, "fund_key", out["scheme_code"].map(fund_key))
    groups = [
        asset_group(name, detail if isinstance(detail, str) else None)
        for name, detail in zip(out["asset_class"], out["sub_category"], strict=True)
    ]
    out.insert(out.columns.get_loc("asset_class"), "asset_group", groups)
    sectors = [
        sector(name, group, detail if isinstance(detail, str) else None)
        for name, group, detail in zip(
            out["base_fund_name"], out["asset_group"], out["sub_category"], strict=True)
    ]
    out.insert(out.columns.get_loc("sub_category") + 1, "sector", sectors)
    plans = [
        plan_group(plan, detail if isinstance(detail, str) else None)
        for plan, detail in zip(out["plan_type"], out["sub_category"], strict=True)
    ]
    out.insert(out.columns.get_loc("option_type"), "plan_group", plans)
    labels = [
        fund_label(name, group)
        for name, group in zip(out["fund_name"], out["plan_group"], strict=True)
    ]
    out.insert(out.columns.get_loc("base_fund_name") + 1, "fund_label", labels)
    return out.sort_values("fund_key").reset_index(drop=True)


def combine_navs(adjusted: pd.DataFrame, yahoo: pd.DataFrame) -> pd.DataFrame:
    """Put adjusted AMFI NAVs and Yahoo prices in one table.

    Args:
        adjusted: Output of `adjust_nav.adjust`.
        yahoo: Clean Yahoo prices, bad ticks removed.

    Returns:
        scheme_code, date, nav_adj and quality_flag.
    """
    prices = yahoo.rename(columns={"ticker": "scheme_code", "nav": "nav_adj"})
    prices = prices.assign(quality_flag="ok")
    columns = ["scheme_code", "date", "nav_adj", "quality_flag"]
    amfi = adjusted[columns].astype({"scheme_code": "str", "quality_flag": "str"})
    return pd.concat([amfi, prices[columns]], ignore_index=True)


def build_fct_fund_metrics(
    navs: pd.DataFrame, funds: pd.DataFrame, latest: pd.DataFrame, benchmark: pd.Series
) -> pd.DataFrame:
    """Calculate the latest metrics for every fund, with the shared formulas.

    Args:
        navs: Output of `combine_navs`.
        funds: scheme_name and category, indexed by scheme_code.
        latest: latest_nav and latest_nav_date, indexed by scheme_code.
        benchmark: Nifty 50 closing levels.

    Returns:
        One row per fund. Only AMFI funds that can be compared are eligible, so
        an ETF with both a NAV and a market price is not counted twice.
    """
    rates = risk_free_rates(benchmark.index)
    out = build_fund_metrics(navs, funds, benchmark, rates).drop(columns="coverage_1y")
    as_of = benchmark.index[-1]
    weekdays = pd.bdate_range(as_of - pd.DateOffset(years=1), as_of)
    average_rate = average_risk_free_rate(weekdays) * 100
    cash = is_cash_fund(funds["scheme_name"], funds["category"])
    out["treynor"] = [
        None if is_cash else compute_treynor(growth, slope, average_rate)
        for growth, slope, is_cash in zip(
            (out["cagr_1y"] * 100).astype(object).where(out["cagr_1y"].notna(), None),
            out["beta"].astype(object).where(out["beta"].notna(), None),
            cash, strict=True,
        )
    ]
    out["treynor"] = out["treynor"].astype(float) / 100  # Decimal, like the returns.
    out["risk_tier"] = (out["volatility_1y"] * 100).map(risk_tier)
    yahoo = ~out.index.str.isdigit()
    out.loc[yahoo, "is_metric_eligible"] = False
    out.loc[yahoo, "ineligible_reason"] = YAHOO_REASON
    out = out.join(latest)
    out.insert(0, "fund_key", out.index.map(fund_key))
    out.insert(1, "as_of_date_key", date_key(out.pop("as_of_date")))
    return out.sort_values("fund_key").reset_index(drop=True)


def build_fct_nav_monthly(
    navs: pd.DataFrame, codes: pd.Series, as_of: pd.Timestamp
) -> pd.DataFrame:
    """Keep each fund's last adjusted NAV of every month.

    Args:
        navs: Output of `combine_navs`.
        codes: scheme_code values in dim_fund. Other funds are left out.
        as_of: Last date to use.

    Returns:
        One row per fund and month. nav_date is the day the NAV belongs to.
    """
    usable = navs[navs["nav_adj"].notna() & (navs["date"] <= as_of)]
    usable = usable[usable["scheme_code"].isin(codes)].sort_values(["scheme_code", "date"])
    month_end = usable["date"].dt.to_period("M").dt.end_time.dt.normalize()
    usable = usable.assign(month_end_date=month_end)
    last = usable.drop_duplicates(["scheme_code", "month_end_date"], keep="last")
    keys = {code: fund_key(code) for code in last["scheme_code"].unique()}
    out = pd.DataFrame({
        "fund_key": last["scheme_code"].map(keys).astype("int64"),
        "date_key": date_key(last["month_end_date"]),
        "month_end_date": last["month_end_date"],
        "nav_date": last["date"],
        "nav_adj": last["nav_adj"],
    })
    return out.sort_values(["fund_key", "date_key"]).reset_index(drop=True)


def build_fct_fund_year(monthly: pd.DataFrame, usable: pd.Series) -> pd.DataFrame:
    """Work out each fund's return in each calendar year.

    A year needs a price at the end of the year before, so a fund's first part-year is
    left out. The last year runs only up to the newest price.

    Args:
        monthly: Output of `build_fct_nav_monthly`.
        usable: fund_key values to keep.

    Returns:
        fund_key, year, year_label and year_return.
    """
    rows = monthly[monthly["fund_key"].isin(usable)].sort_values(["fund_key", "date_key"])
    ends = rows.assign(year=rows["date_key"] // 10_000).groupby(["fund_key", "year"]).tail(1)
    by_fund = ends.groupby("fund_key")
    out = ends[["fund_key", "year"]].copy()
    out["year_return"] = ends["nav_adj"] / by_fund["nav_adj"].shift() - 1
    follows = (ends["year"] - by_fund["year"].shift()) == 1
    # The earlier price must be a December one, and so must the later one in a full year.
    from_december = by_fund["date_key"].shift() // 100 % 100 == DECEMBER
    newest = rows["date_key"].max() // 100
    to_end = (ends["date_key"] // 100 % 100 == DECEMBER) | (ends["date_key"] // 100 == newest)
    out = out[follows & from_december & to_end]
    last = pd.Timestamp(str(rows["date_key"].max()))
    part = f"{last.year} to {last:%b}" if last.month != DECEMBER else str(last.year)
    out.insert(2, "year_label", out["year"].astype(str).where(out["year"] != last.year, part))
    return out.sort_values(["fund_key", "year"]).reset_index(drop=True)


def build_fct_market_months(
    monthly: pd.DataFrame, usable: pd.Series, benchmark_key: int
) -> pd.DataFrame:
    """Average each fund's monthly return in months when the Nifty 50 rose and fell.

    Args:
        monthly: Output of `build_fct_nav_monthly`.
        usable: fund_key values to keep.
        benchmark_key: fund_key of the Nifty 50.

    Returns:
        fund_key, months counted and average return for each kind of month. Funds with
        fewer than MIN_PHASE_MONTHS months are left out.
    """
    wanted = monthly[monthly["fund_key"].isin([*usable, benchmark_key])]
    prices = wanted.pivot(index="date_key", columns="fund_key", values="nav_adj").sort_index()
    returns = prices.pct_change(fill_method=None)
    rose = returns[benchmark_key] > 0
    fell = returns[benchmark_key] < 0
    out = pd.DataFrame({
        "months_rising": returns[rose].count(),
        "months_falling": returns[fell].count(),
        "return_rising": returns[rose].mean(),
        "return_falling": returns[fell].mean(),
    })
    out = out[out["months_rising"] + out["months_falling"] >= MIN_PHASE_MONTHS]
    return out.rename_axis("fund_key").reset_index()


def build_fct_plan_gap(dim_fund: pd.DataFrame, metrics: pd.DataFrame) -> pd.DataFrame:
    """Match each Direct plan to the Regular plan of the same fund and compare returns.

    Both plans hold the same portfolio, so the gap is mostly the distributor's commission.

    Args:
        dim_fund: Output of `build_dim_fund`.
        metrics: Output of `build_fct_fund_metrics`.

    Returns:
        One row per pair: fund_key of the Direct plan, regular_fund_key and the gap in
        yearly return over 1, 3 and 5 years. Names that match more than once are left out.
    """
    funds = dim_fund.merge(metrics[metrics["is_metric_eligible"]], on="fund_key")
    funds["match"] = (
        funds["base_fund_name"].str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
    )
    keys = ["match", "amc_name", "sub_category"]
    columns = ["fund_key", *keys, "cagr_1y", "cagr_3y", "cagr_5y"]
    direct, regular = (
        funds.loc[funds["plan_group"] == plan, columns].drop_duplicates(keys, keep=False)
        for plan in ("Direct", "Regular")
    )
    pairs = direct.merge(regular, on=keys, suffixes=("", "_regular"), validate="one_to_one")
    out = pairs[["fund_key"]].copy()
    out["regular_fund_key"] = pairs["fund_key_regular"]
    for years in (1, 3, 5):
        out[f"gap_{years}y"] = pairs[f"cagr_{years}y"] - pairs[f"cagr_{years}y_regular"]
    return out.sort_values("fund_key").reset_index(drop=True)


def build_fct_shortlist(shortlist: pd.DataFrame, summary: dict) -> pd.DataFrame:
    """Reshape the five shortlisted funds.

    Args:
        shortlist: Contents of shortlist.csv.
        summary: Contents of the shortlist's summary.json.

    Returns:
        One row per fund. The screen looks back 756 trading days, so its figures
        differ a little from the 3-calendar-year ones in fct_fund_metrics.
    """
    kept = summary["weight_sensitivity"]["appearance_rate"]
    out = shortlist.rename(columns={
        "cagr": "cagr_756d", "volatility": "volatility_756d", "max_drawdown": "max_drawdown_756d",
        "beta": "beta_756d", "sortino": "sortino_756d",
    })
    out.insert(0, "fund_key", out["scheme_code"].map(fund_key))
    out["as_of_date_key"] = int(summary["as_of"].replace("-", ""))
    out["role"] = out["category"].map(ROLES)
    out["weight_test_rate"] = out["scheme_code"].map(kept)
    out["fund_label"] = out["scheme_name"].map(short_fund_name)
    return out[["fund_key", "as_of_date_key", "rank", "fund_label", "category", "role", "score",
                "cagr_756d", "volatility_756d", "max_drawdown_756d", "beta_756d", "sortino_756d",
                "downside_capture", "consistency", "weight_test_rate"]]


def build_fct_shortlist_steps(summary: dict) -> pd.DataFrame:
    """List how many funds were left after each screening step.

    Args:
        summary: Contents of the shortlist's summary.json.

    Returns:
        step_order, step and funds_left.
    """
    return pd.DataFrame({
        "step_order": range(1, len(SCREENING_STEPS) + 1),
        "step": list(SCREENING_STEPS.values()),
        "funds_left": [summary["funnel"][key] for key in SCREENING_STEPS],
    })


def build_fct_walk_forward(windows: pd.DataFrame) -> pd.DataFrame:
    """Turn the walk-forward results into one row per window and approach.

    Args:
        windows: Contents of walk_forward.csv.

    Returns:
        window_start, its date_key, approach, approach_order, return_1y and max_drawdown.
    """
    start = pd.to_datetime(windows["formation"])
    parts = [
        pd.DataFrame({
            "window_start": start,
            "date_key": date_key(start),
            "approach": label,
            "approach_order": order,
            "return_1y": windows[f"{column}_return"],
            "max_drawdown": windows[f"{column}_drawdown"],
        })
        for order, (column, label) in enumerate(APPROACHES.items(), start=1)
    ]
    return pd.concat(parts).sort_values("window_start", kind="stable").reset_index(drop=True)


def investor_key(investor_ids: pd.Series) -> pd.Series:
    """Turn ids such as INV00012 into whole numbers."""
    return investor_ids.str.removeprefix("INV").astype("int64")


def build_demo_tables(
    transactions: pd.DataFrame, navs: pd.DataFrame, as_of: pd.Timestamp
) -> dict[str, pd.DataFrame]:
    """Build the three synthetic investor tables.

    Args:
        transactions: Clean synthetic transactions.
        navs: Output of `combine_navs`.
        as_of: Date used to value the holdings.

    Returns:
        Tables by name. Amounts and units are positive for redemptions too.
    """
    ids = sorted(transactions["investor_id"].unique())
    people = synthetic_investors(ids)
    investors = pd.DataFrame({
        "investor_key": investor_key(people["investor_id"]),
        "investor_id": people["investor_id"],
        "segment": people["investor_segment"],
        "age_group": people["age_group"],
        "state": people["state"],
        "risk_profile": people["risk_profile"],
        "is_synthetic": True,
    })
    ordered = transactions.sort_values(
        ["transaction_date", "investor_id", "scheme_code"], kind="stable"
    )
    codes = ordered["scheme_code"].astype(str)
    trades = pd.DataFrame({
        "investor_key": investor_key(ordered["investor_id"]),
        "fund_key": codes.map(fund_key),
        "date_key": date_key(ordered["transaction_date"]),
        "type": ordered["transaction_type"],
        "amount": ordered["amount"],
        "units": ordered["units"],
        "is_synthetic": True,
    }).reset_index(drop=True)
    trades.insert(0, "transaction_key", trades.index + 1)

    signed = trades["units"].where(trades["type"] != "Redemption", -trades["units"])
    held = signed.groupby([trades["investor_key"], trades["fund_key"]]).sum()
    held = held[held > MIN_UNITS].rename("units_held").reset_index()
    usable = navs[navs["scheme_code"].isin(codes.unique()) & navs["nav_adj"].notna()]
    usable = usable[usable["date"] <= as_of].sort_values("date")
    price = usable.groupby("scheme_code")["nav_adj"].last().rename(index=fund_key)
    held["aum_inr"] = held["units_held"] * held["fund_key"].map(price)
    held["is_synthetic"] = True
    return {
        "dim_investor_demo": investors,
        "fct_transactions_demo": trades,
        "fct_holdings_demo": held,
    }


def build_all(adjusted: pd.DataFrame | None = None) -> dict[str, pd.DataFrame]:
    """Read the inputs and build every table.

    Args:
        adjusted: Output of `adjust_nav.adjust`. Defaults to nav_adjusted.parquet.

    Returns:
        Tables by file name.
    """
    amfi = pd.read_parquet(latest_file(PROCESSED_DIR, "nav_amfi_clean_*.parquet"))
    yahoo = drop_bad_ticks(pd.read_parquet(latest_file(PROCESSED_DIR, "nav_yahoo_clean_*.parquet")))
    transactions = pd.read_parquet(latest_file(PROCESSED_DIR, "transactions_clean_*.parquet"))
    if adjusted is None:
        adjusted = pd.read_parquet(PROCESSED_DIR / "nav_adjusted.parquet")
    shortlist = pd.read_csv(SHORTLIST_DIR / "shortlist.csv", dtype={"scheme_code": str})
    windows = pd.read_csv(SHORTLIST_DIR / "walk_forward.csv")
    summary = json.loads((SHORTLIST_DIR / "summary.json").read_text(encoding="utf-8"))
    benchmark = load_benchmark()
    as_of = benchmark.index[-1]

    navs = combine_navs(adjusted, yahoo)
    dim_fund = build_dim_fund(amfi, yahoo)
    funds = pd.concat([
        amfi.rename(columns={"ticker": "scheme_code", "name": "scheme_name"})
        .astype({"scheme_code": "str"}),
        yahoo.drop_duplicates("ticker").rename(
            columns={"ticker": "scheme_code", "name": "scheme_name"}).assign(category=""),
    ]).set_index("scheme_code")[["scheme_name", "category"]]
    newest = pd.concat([amfi, yahoo]).sort_values("date").astype({"ticker": "str"})
    latest = newest.groupby("ticker").agg(
        latest_nav=("nav", "last"), latest_nav_date=("date", "last")
    )
    metrics = build_fct_fund_metrics(navs, funds, latest, benchmark)
    monthly = build_fct_nav_monthly(navs, dim_fund["scheme_code"], as_of)
    index_keys = dim_fund.loc[dim_fund["is_benchmark"], "fund_key"]
    usable = pd.concat([metrics.loc[metrics["is_metric_eligible"], "fund_key"], index_keys])
    return {
        "dim_date": build_dim_date(),
        "dim_fund": dim_fund,
        "fct_fund_metrics": metrics,
        "fct_fund_year": build_fct_fund_year(monthly, usable),
        "fct_market_months": build_fct_market_months(monthly, usable, fund_key(NIFTY_50)),
        "fct_nav_monthly": monthly,
        "fct_plan_gap": build_fct_plan_gap(dim_fund, metrics),
        "fct_shortlist": build_fct_shortlist(shortlist, summary),
        "fct_shortlist_steps": build_fct_shortlist_steps(summary),
        "fct_walk_forward": build_fct_walk_forward(windows),
        **build_demo_tables(transactions, navs, as_of),
    }


def main() -> None:
    """Build every table and write it to the chosen folder."""
    parser = argparse.ArgumentParser(description="Build the final tables in Python")
    parser.add_argument("--output", type=Path, required=True, help="folder for the files")
    output = parser.parse_args().output
    if output.resolve() == PUBLISHED_DIR:
        parser.error("dbt makes the files in data/marts. Choose another folder.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
    try:
        tables = build_all()
        output.mkdir(parents=True, exist_ok=True)
        for name, table in tables.items():
            table.to_parquet(output / f"{name}.parquet", index=False, compression="zstd")
            logger.info("%s: %s rows", name, f"{len(table):,}")
    except (OSError, KeyError) as exc:
        logger.error("Could not build the marts. Run adjust_nav.py first. %s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
