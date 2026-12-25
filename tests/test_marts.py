"""Check the published marts: keys, dates, and the same numbers everywhere."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from scripts.etl.build_marts import (
    APPROACHES,
    build_dim_date,
    build_fct_fund_year,
    build_fct_market_months,
    build_fct_nav_monthly,
    fund_key,
)
from scripts.etl.fund_labels import (
    asset_group,
    base_fund_name,
    plan_group,
    plan_option,
    sector,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "streamlit"))

from utils import snapshot  # noqa: E402

MARTS = PROJECT_ROOT / "data" / "marts"
UNIQUE_KEYS = {
    "dim_date": ["date_key"],
    "dim_fund": ["fund_key"],
    "fct_fund_metrics": ["fund_key"],
    "fct_fund_year": ["fund_key", "year"],
    "fct_market_months": ["fund_key"],
    "fct_plan_gap": ["fund_key"],
    "fct_nav_monthly": ["fund_key", "date_key"],
    "fct_shortlist": ["fund_key"],
    "fct_shortlist_steps": ["step_order"],
    "fct_walk_forward": ["window_start", "approach"],
    "dim_investor_demo": ["investor_key"],
    "fct_transactions_demo": ["transaction_key"],
    "fct_holdings_demo": ["investor_key", "fund_key"],
}
PARENTS = {
    "fund_key": ("dim_fund", "fund_key"),
    "date_key": ("dim_date", "date_key"),
    "as_of_date_key": ("dim_date", "date_key"),
    "investor_key": ("dim_investor_demo", "investor_key"),
}


@pytest.fixture(scope="module")
def marts() -> dict[str, pd.DataFrame]:
    return {name: pd.read_parquet(MARTS / f"{name}.parquet") for name in UNIQUE_KEYS}


def test_the_folder_holds_exactly_these_tables() -> None:
    assert {path.stem for path in MARTS.glob("*.parquet")} == set(UNIQUE_KEYS)


@pytest.mark.parametrize("name", UNIQUE_KEYS)
def test_keys_are_unique_and_filled(marts: dict[str, pd.DataFrame], name: str) -> None:
    table = marts[name]
    assert not table.empty
    assert not table.duplicated(UNIQUE_KEYS[name]).any()
    keys = [column for column in table if column.endswith("_key")]
    assert table[keys + UNIQUE_KEYS[name]].notna().all().all()
    assert all(pd.api.types.is_integer_dtype(table[column]) for column in keys)


@pytest.mark.parametrize("name", UNIQUE_KEYS)
def test_every_key_exists_in_its_parent(marts: dict[str, pd.DataFrame], name: str) -> None:
    for column, (parent, key) in PARENTS.items():
        if column in marts[name]:
            assert marts[name][column].isin(marts[parent][key]).all(), column


def test_scheme_codes_are_unique_and_keys_are_stable(marts: dict[str, pd.DataFrame]) -> None:
    funds = marts["dim_fund"]
    assert funds["scheme_code"].is_unique
    assert (funds["scheme_code"].map(fund_key) == funds["fund_key"]).all()
    assert fund_key("119843") == 119843
    assert fund_key("^NSEI") == 1_594_418_980
    assert funds["fund_key"].max() < 2**31


def test_dates_cover_2015_to_2030() -> None:
    dates = build_dim_date().set_index("full_date")
    assert dates.index[0] == pd.Timestamp("2015-01-01")
    assert dates.index[-1] == pd.Timestamp("2030-12-31")
    assert len(dates) == 5844
    assert dates.loc["2026-03-31", ["financial_year", "financial_quarter"]].tolist() == [
        "FY2025-26", "Q4FY26"]
    assert dates.loc["2026-04-01", ["financial_year", "financial_quarter"]].tolist() == [
        "FY2026-27", "Q1FY27"]


def test_monthly_nav_keeps_the_last_nav_of_each_month() -> None:
    navs = pd.DataFrame({
        "scheme_code": ["1", "1", "1", "2", "1"],
        "date": pd.to_datetime(
            ["2026-01-05", "2026-01-30", "2026-02-10", "2026-01-30", "2026-02-20"]),
        "nav_adj": [10.0, 11.0, 12.0, 99.0, 13.0],
    })
    out = build_fct_nav_monthly(navs, pd.Series(["1"]), pd.Timestamp("2026-02-15"))
    assert out["date_key"].tolist() == [20260131, 20260228]
    assert out["nav_adj"].tolist() == [11.0, 12.0]
    assert out["nav_date"].tolist() == [pd.Timestamp("2026-01-30"), pd.Timestamp("2026-02-10")]


def test_base_name_drops_plan_and_option() -> None:
    assert base_fund_name("HDFC Top 100 Fund - Direct Plan - Growth Option") == "HDFC Top 100 Fund"
    assert base_fund_name("Nifty 50") == "Nifty 50"


def test_dividend_yield_is_a_fund_type_not_a_payout(marts: dict[str, pd.DataFrame]) -> None:
    assert plan_option("HDFC Dividend Yield Fund - Growth Plan") == ("Regular", "Growth")
    assert plan_option("HDFC Dividend Yield Fund - IDCW Plan") == ("Regular", "IDCW")
    assert plan_option("Some Fund - Direct Plan - Dividend Payout") == ("Direct", "IDCW")
    assert base_fund_name("UTI-Dividend Yield Fund.-Growth") == "UTI-Dividend Yield Fund."
    funds = marts["dim_fund"].merge(marts["fct_fund_metrics"], on="fund_key")
    funds = funds[funds["sub_category"] == "Dividend Yield Fund"]
    assert set(funds.loc[funds["is_metric_eligible"], "option_type"]) == {"Growth"}


def test_screening_steps_only_get_smaller(marts: dict[str, pd.DataFrame]) -> None:
    steps = marts["fct_shortlist_steps"].sort_values("step_order")
    assert steps["funds_left"].is_monotonic_decreasing
    assert steps["funds_left"].iloc[-1] == len(marts["fct_shortlist"])


def test_etfs_are_not_called_regular_plans(marts: dict[str, pd.DataFrame]) -> None:
    funds = marts["dim_fund"]
    assert set(funds["plan_group"]) == {"Direct", "Regular", "ETF", "Index"}
    assert set(funds.loc[funds["asset_group"] == "Gold", "plan_group"]) == {"ETF"}
    assert plan_group("Regular", "Other  ETFs") == "ETF"
    assert plan_group("Direct", "FoF Domestic") == "Direct"
    assert plan_group("Regular", None) == "Regular"
    other = funds[~funds["plan_group"].isin(["ETF", "Index"])]
    assert (other["plan_group"] == other["plan_type"]).all()


@pytest.mark.parametrize(("name", "expected"), [
    ("SBI Nifty PSU Bank ETF", "Banking & finance"),
    ("SBI COMMA Fund", "Energy & materials"),
    ("Navi NiftyIT Index Fund", "Technology"),
    ("DSP India T.I.G.E.R. Fund", "Infrastructure"),
    ("Bank of India Consumption Fund", "Consumption"),
    ("Kotak CRISIL-IBX Financial Services 3-6 Months Debt Index Fund", None),
    ("ITI Nifty 50 Index Fund", None),
])
def test_sector_comes_from_the_fund_name(name: str, expected: str | None) -> None:
    assert sector(name, "Index funds and ETFs", "Index Funds") == expected


def test_only_theme_and_index_funds_get_a_sector() -> None:
    assert sector("Bank of India Business Cycle Fund", "Equity", "Sectoral/ Thematic") \
        == "Broad theme"
    assert sector("HDFC Banking and PSU Debt Fund", "Debt", "Banking and PSU Fund") is None
    assert sector("ICICI Prudential Large Cap Fund", "Equity", "Large Cap Fund") is None


def test_every_theme_fund_has_a_sector(marts: dict[str, pd.DataFrame]) -> None:
    funds = marts["dim_fund"]
    theme = (funds["asset_group"] == "Equity") & (
        funds["sub_category"].fillna("").str.contains("Thematic")
    )
    assert funds.loc[theme, "sector"].notna().all()


def test_fund_years_start_from_a_december_price() -> None:
    monthly = pd.DataFrame({
        "fund_key": [1, 1, 1, 1, 2, 2],
        "date_key": [20231231, 20241231, 20250630, 20260531, 20240630, 20241231],
        "nav_adj": [10.0, 12.0, 15.0, 18.0, 5.0, 6.0],
    })
    out = build_fct_fund_year(monthly, pd.Series([1, 2]))
    # Fund 1 stops in June 2025, so 2025 and 2026 have no fair yearly return.
    assert out[["fund_key", "year"]].to_numpy().tolist() == [[1, 2024]]
    assert out["year_return"].iloc[0] == pytest.approx(0.2)


def test_market_months_follow_the_index() -> None:
    dates = [int(f"{2021 + n // 12}{n % 12 + 1:02d}28") for n in range(37)]
    index = [100.0]
    for n in range(36):
        index.append(index[-1] * (1.10 if n % 2 else 0.95))
    monthly = pd.concat([
        pd.DataFrame({"fund_key": key, "date_key": dates, "nav_adj": nav})
        for key, nav in ((9, index), (1, [value * 2 for value in index]))
    ])
    out = build_fct_market_months(monthly, pd.Series([1]), 9).set_index("fund_key")
    assert out.loc[1, ["months_rising", "months_falling"]].tolist() == [18, 18]
    assert out.loc[1, "return_rising"] == pytest.approx(0.10)
    assert out.loc[1, "return_falling"] == pytest.approx(-0.05)


def test_plan_gap_pairs_are_the_same_fund(marts: dict[str, pd.DataFrame]) -> None:
    funds = marts["dim_fund"].set_index("fund_key")
    gap = marts["fct_plan_gap"]
    direct, regular = funds.loc[gap["fund_key"]], funds.loc[gap["regular_fund_key"]]
    assert set(direct["plan_group"]) == {"Direct"}
    assert set(regular["plan_group"]) == {"Regular"}
    assert (direct["amc_name"].to_numpy() == regular["amc_name"].to_numpy()).all()
    assert gap["regular_fund_key"].is_unique
    # Both plans hold the same shares, so a Direct plan should not really earn less.
    assert (gap["gap_3y"].dropna() > -0.001).all()


def test_every_fund_has_one_clear_asset_group(marts: dict[str, pd.DataFrame]) -> None:
    funds = marts["dim_fund"]
    assert set(funds["asset_group"]) == {
        "Equity", "Debt", "Hybrid", "Gold", "Index funds and ETFs", "Fund of funds",
        "Solution oriented", "Benchmark index",
    }
    assert set(funds.loc[funds["is_benchmark"], "asset_group"]) == {"Benchmark index"}
    assert asset_group("Other Scheme", "Other  ETFs") == "Index funds and ETFs"
    with pytest.raises(ValueError, match="No asset group"):
        asset_group("New Scheme", None)


def test_investor_tables_are_marked_synthetic(marts: dict[str, pd.DataFrame]) -> None:
    for name, table in marts.items():
        if name.endswith("_demo"):
            assert table["is_synthetic"].all()
        else:
            assert "investor_key" not in table


def test_holdings_equal_purchases_minus_redemptions(marts: dict[str, pd.DataFrame]) -> None:
    trades = marts["fct_transactions_demo"]
    signed = trades["units"].where(trades["type"] != "Redemption", -trades["units"])
    held = marts["fct_holdings_demo"]
    assert held["units_held"].sum() == pytest.approx(signed.sum())
    assert (held[["units_held", "aum_inr"]] > 0).all().all()


def test_returns_are_decimals_and_ineligible_funds_say_why(marts: dict[str, pd.DataFrame]) -> None:
    metrics = marts["fct_fund_metrics"]
    eligible = metrics[metrics["is_metric_eligible"]]
    assert eligible["return_1y"].notna().all()
    assert eligible["return_1y"].abs().median() < 1
    assert eligible["max_drawdown_1y"].between(-1, 0).all()
    assert (metrics["is_metric_eligible"] == (metrics["ineligible_reason"] == "")).all()
    sources = marts["dim_fund"].set_index("fund_key")["source"]
    assert (eligible["fund_key"].map(sources) == "amfi").all()


def test_marts_match_the_numbers_of_record(marts: dict[str, pd.DataFrame]) -> None:
    record = json.loads((PROJECT_ROOT / "docs/metrics.json").read_text(encoding="utf-8"))
    funds, universe = marts["dim_fund"], record["universe"]
    amfi = funds[funds["source"] == "amfi"]
    assert len(funds) == universe["dim_fund_rows"]
    assert len(amfi) == universe["schemes_listed"]
    assert amfi["is_live"].sum() == universe["schemes_live"]
    assert amfi["amc_name"].nunique() == universe["amcs_listed"]
    assert len(marts["dim_investor_demo"]) == record["synthetic_investor_data"]["investors"]
    assert len(marts["fct_transactions_demo"]) == record["synthetic_investor_data"]["transactions"]

    test = record["moderate_risk_shortlist"]["walk_forward"]
    windows = marts["fct_walk_forward"].groupby("approach")
    means = windows[["return_1y", "max_drawdown"]].mean() * 100
    for column, label in APPROACHES.items():
        assert round(means.loc[label, "return_1y"], 2) == test[f"{column}_return_pct"]
        assert round(means.loc[label, "max_drawdown"], 2) == test[f"{column}_drawdown_pct"]
    dates = {str(key) for name in ("fct_fund_metrics", "fct_shortlist")
             for key in marts[name]["as_of_date_key"]}
    assert dates == {record["moderate_risk_shortlist"]["as_of"].replace("-", "")}


def test_app_shows_the_marts_numbers(marts: dict[str, pd.DataFrame]) -> None:
    app = snapshot.fund_performance()
    app.index = app["scheme_code"].map(fund_key)
    assert "max_drawdown_1y" not in app  # A decimal beside percentages would mislead.
    metrics = marts["fct_fund_metrics"].set_index("fund_key").loc[app.index]
    assert len(app) == 16
    for shown, stored, scale in (
        ("cagr_1y", "cagr_1y", 100), ("alpha", "alpha", 100), ("sharpe_ratio", "sharpe", 1),
        ("max_drawdown", "max_drawdown_3y", 100), ("treynor_ratio", "treynor", 100),
    ):
        expected = (metrics[stored] * scale).tolist()
        assert app[shown].tolist() == pytest.approx(expected, abs=1e-4, nan_ok=True)

    results = pd.read_csv(
        PROJECT_ROOT / "docs/analysis/moderate_risk/shortlist.csv", dtype={"scheme_code": str})
    shown = snapshot.shortlist()
    assert shown["scheme_code"].tolist() == results["scheme_code"].tolist()
    assert shown["scheme_name"].tolist() == results["scheme_name"].tolist()
    assert shown["cagr"].tolist() == pytest.approx(results["cagr"].tolist())
    assert shown["role"].notna().all()
