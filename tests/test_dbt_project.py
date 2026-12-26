"""Checks on the dbt project that don't need dbt installed."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from scripts.analysis.check_dbt_parity import GARBLED_APOSTROPHE, Comparison, compare
from scripts.analytics.fund_metrics import latest_file
from scripts.etl.fund_labels import asset_group, split_category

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
        asset_class, sub_category = split_category(row["amfi_category"])
        assert row["asset_class"] == asset_class
        assert row["sub_category"] == (sub_category or "")
        assert row["asset_group"] == asset_group(asset_class, sub_category)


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
