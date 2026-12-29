"""Checks on the dbt project that don't need dbt installed."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from scripts.analysis import profile_nav_breaks
from scripts.analysis.check_dbt_parity import GARBLED_APOSTROPHE, Comparison, compare
from scripts.analytics import fund_metrics
from scripts.analytics.fund_metrics import latest_file
from scripts.etl.fund_labels import asset_group, map_category, split_category
from scripts.transformation import adjust_nav

ROOT = Path(__file__).resolve().parents[1]
DBT = ROOT / "dbt"


@pytest.fixture(scope="module")
def mapping() -> list[dict[str, str]]:
    """Read the category seed."""
    with (DBT / "seeds" / "category_mapping.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def test_category_seed_matches_the_python_rules(mapping: list[dict[str, str]]) -> None:
    """The seed and fund_labels.py must put every category in the same group."""
    for row in mapping:
        assert row["asset_group"] == asset_group(row["asset_class"], row["sub_category"])


def test_old_categories_keep_their_own_words(mapping: list[dict[str, str]]) -> None:
    """Every category AMFI used in May 2026 is split into its own two parts."""
    raw = pd.read_parquet(
        ROOT / "data" / "raw" / "amfi_nav_current_20260529.parquet", columns=["scheme_type"]
    )["scheme_type"].str.replace(GARBLED_APOSTROPHE, "'", regex=False)
    rows = {row["amfi_category"]: row for row in mapping}
    for name in raw.unique():
        asset_class, sub_category = split_category(name)
        assert rows[name]["asset_class"] == asset_class
        assert rows[name]["sub_category"] == (sub_category or "")


def test_unknown_category_is_refused() -> None:
    """A category AMFI adds later must stop the run, not get a guessed group."""
    assert map_category("Open Ended Schemes(Equity Schemes - Thematic Fund)") == (
        "Equity Scheme", "Sectoral/ Thematic"
    )
    with pytest.raises(ValueError, match="new AMFI category"):
        map_category("Open Ended Schemes(Moon Schemes - Crater Fund)")


def test_category_seed_covers_the_latest_amfi_list(mapping: list[dict[str, str]]) -> None:
    """Every category in the raw file is in the seed, once."""
    path = latest_file(ROOT / "data" / "raw", "amfi_nav_current_*.parquet")
    raw = pd.read_parquet(path, columns=["scheme_type"])["scheme_type"]
    wanted = {name.replace(GARBLED_APOSTROPHE, "'") for name in raw.unique()}
    names = [row["amfi_category"] for row in mapping]
    assert len(names) == len(set(names))
    assert wanted <= set(names)


def test_dbt_and_the_app_use_the_same_duckdb() -> None:
    """Both environments open the same database file, so the versions must agree."""
    pins = []
    for name in ("requirements.txt", "requirements-dbt.txt"):
        found = re.search(r"^duckdb==(\S+)", (ROOT / name).read_text(encoding="utf-8"), re.M)
        assert found, name
        pins.append(found.group(1))
    assert pins[0] == pins[1]


def test_dbt_and_python_use_the_same_limits() -> None:
    """The limits are written in two places, so a change in one must fail here."""
    text = (DBT / "dbt_project.yml").read_text(encoding="utf-8")
    limits = dict(re.findall(r"^  (\w+): (\[.*?\]|[\d.]+)", text, re.M))
    minimums = re.search(r"^  min_returns: \{(.*?)\}", text, re.M).group(1)
    pairs = [pair.split(":") for pair in minimums.split(",")]
    assert {int(years): int(count) for years, count in pairs} == fund_metrics.MIN_RETURNS
    assert profile_nav_breaks.LIVE_WITHIN_DAYS == fund_metrics.LIVE_WITHIN.days
    assert limits.pop("split_sizes") == str(list(profile_nav_breaks.SPLIT_SIZES))
    assert {name: float(value) for name, value in limits.items()} == {
        "break_threshold": profile_nav_breaks.BREAK_THRESHOLD,
        "split_tolerance": profile_nav_breaks.SPLIT_TOLERANCE,
        "hold_days": profile_nav_breaks.HOLD_DAYS,
        "live_within_days": profile_nav_breaks.LIVE_WITHIN_DAYS,
        "listed_live_days": fund_metrics.LISTED_LIVE_WITHIN.days,
        "bad_tick_move": adjust_nav.BAD_TICK_MOVE,
        "max_bad_run": adjust_nav.MAX_BAD_RUN,
        "trading_days": fund_metrics.TRADING_DAYS,
        "days_per_year": fund_metrics.DAYS_PER_YEAR,
        "max_start_gap_days": fund_metrics.MAX_START_GAP.days,
        "risk_years": fund_metrics.RISK_YEARS,
        "market_years": fund_metrics.MARKET_YEARS,
        "min_coverage": fund_metrics.MIN_COVERAGE,
        "min_std": fund_metrics.MIN_STD,
    }


def test_calculated_columns_may_differ_by_rounding_only() -> None:
    """Rounding passes, but a real change or a value that is missing on one side fails."""
    def matches(value: str) -> bool:
        check = Comparison(
            "one", "SELECT 1 AS id, 0.1::DOUBLE AS x", f"SELECT 1 AS id, {value}::DOUBLE AS x",
            keys=("id",), close=("x",),
        )
        return compare(duckdb.connect(), check).matches

    assert matches("0.1 + 1e-15")
    assert not matches("0.1000001")
    assert not matches("NULL")


@pytest.mark.parametrize(
    ("actual", "matches"),
    [
        ("SELECT * FROM (VALUES (1), (2))", True),
        ("SELECT * FROM (VALUES (1))", False),
        ("SELECT * FROM (VALUES (1), (2), (2))", False),
        ("SELECT * FROM (VALUES (1), (3))", False),
    ],
    ids=["same", "missing row", "repeated row", "changed value"],
)
def test_compare_finds_every_kind_of_difference(actual: str, matches: bool) -> None:
    """A check that can't fail proves nothing."""
    check = Comparison("numbers", "SELECT * FROM (VALUES (1), (2))", actual)
    assert compare(duckdb.connect(), check).matches is matches


def test_two_empty_tables_do_not_count_as_a_match() -> None:
    """An empty result usually means a wrong path."""
    empty = "SELECT 1 WHERE FALSE"
    assert not compare(duckdb.connect(), Comparison("empty", empty, empty)).matches
