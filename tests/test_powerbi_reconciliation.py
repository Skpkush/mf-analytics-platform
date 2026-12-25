"""Check the SQL that proves the Power BI cards, and the values typed from the report."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.analysis import powerbi_reconciliation as reconciliation

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PAGES = PROJECT_ROOT / "powerbi" / "report" / "mf_analytics.Report" / "definition" / "pages"
MARTS = PROJECT_ROOT / "data" / "marts"


@pytest.fixture(scope="module")
def sql_rows() -> pd.DataFrame:
    return reconciliation.run_sql()


def _value(rows: pd.DataFrame, page: str, choice: str, card: str) -> float:
    chosen = rows[(rows["page"] == page) & (rows["choice"] == choice) & (rows["card"] == card)]
    return chosen["value"].item()


def test_every_card_in_the_report_is_checked(sql_rows: pd.DataFrame) -> None:
    in_report = set()
    for path in PAGES.glob("*/page.json"):
        page = json.loads(path.read_text(encoding="utf-8"))["displayName"]
        for item in path.parent.glob("visuals/*/visual.json"):
            visual = json.loads(item.read_text(encoding="utf-8"))["visual"]
            if visual["visualType"] == "cardVisual":
                title = visual["visualContainerObjects"]["title"][0]["properties"]["text"]
                in_report.add((page, title["expr"]["Literal"]["Value"].strip("'")))
    assert set(zip(sql_rows["page"], sql_rows["card"], strict=True)) == in_report


def test_pages_with_a_filter_have_the_opening_view_and_three_choices(
    sql_rows: pd.DataFrame,
) -> None:
    assert not sql_rows.duplicated(reconciliation.KEYS).any()
    choices = sql_rows.groupby("page")["choice"].nunique().to_dict()
    assert choices == {
        "Summary": 1,
        "Market Overview": 4,
        "Risk": 4,
        "Cost": 4,
        "Fund Detail": 4,
        "Investor Demo": 1,
    }


def test_sql_agrees_with_pandas(sql_rows: pd.DataFrame) -> None:
    labels = pd.read_parquet(MARTS / "dim_fund.parquet")
    funds = pd.read_parquet(MARTS / "fct_fund_metrics.parquet").merge(labels, on="fund_key")
    usable = funds[funds["is_metric_eligible"] & ~funds["is_benchmark"]]
    regular = usable[usable["plan_group"] == "Regular"]
    equity = regular[regular["asset_group"] == "Equity"]
    gaps = pd.read_parquet(MARTS / "fct_plan_gap.parquet")

    market = ("Market Overview", "Regular only")
    assert _value(sql_rows, *market, "Funds counted") == len(regular)
    middle = _value(sql_rows, *market, "Middle equity fund, 5Y return a year")
    assert middle == pytest.approx(equity["cagr_5y"].median())
    fall = _value(sql_rows, "Risk", "Regular only", "Middle equity fund, worst fall")
    assert fall == pytest.approx(equity["max_drawdown_3y"].median())
    gap = _value(sql_rows, "Cost", "All asset groups", "Extra a year from Direct, 3Y")
    assert gap == pytest.approx(gaps["gap_3y"].median())


def test_reconciliation_file_is_up_to_date(sql_rows: pd.DataFrame) -> None:
    saved = pd.read_csv(
        reconciliation.OUTPUT_FILE,
        dtype=str,
        keep_default_na=False,
        encoding=reconciliation.ENCODING,
    )
    assert saved.columns.tolist() == reconciliation.COLUMNS
    keys = reconciliation.KEYS
    assert saved[keys].values.tolist() == sql_rows[keys].values.tolist()
    # Spreadsheet programs may rewrite "1,746" as "1746", so compare the meaning.
    for text, row in zip(saved["sql_value"], sql_rows.itertuples(index=False), strict=True):
        assert reconciliation.matches(text, row.shown, row.value, row.label)


def test_typed_values_do_not_disagree_with_the_sql() -> None:
    rows = reconciliation.check()
    wrong = rows[rows["result"] == "MISMATCH"]
    assert wrong[[*reconciliation.KEYS, "powerbi_value"]].values.tolist() == []


@pytest.mark.parametrize(
    ("typed", "shown", "value", "label", "expected"),
    [
        ("14.8%", "percent1", 0.14790, None, True),
        ("14.9%", "percent1", 0.14790, None, False),
        ("14.8", "percent1", 0.14790, None, False),
        ("+0.6%", "percent1", 0.005566, None, True),
        ("1,746", "count", 1746, None, True),
        ("1747", "count", 1746, None, False),
        ("₹24,04,64,098", "rupees", 240464098.2, None, True),
        ("8 of 17", "text", None, "8 of 17", True),
        ("9 of 17", "text", None, "8 of 17", False),
        ("--", "percent1", float("nan"), None, True),
        ("0.0%", "percent1", float("nan"), None, False),
        ("blank", "percent1", 0.1, None, False),
        ("not a number", "count", 5, None, False),
    ],
)
def test_typed_values_are_compared_as_shown(
    typed: str, shown: str, value: float | None, label: str | None, expected: bool
) -> None:
    assert reconciliation.matches(typed, shown, value, label) is expected


def test_rebuilding_keeps_typed_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reconciliation, "OUTPUT_FILE", tmp_path / "reconciliation.csv")
    rows = reconciliation.build()
    rows.loc[0, "powerbi_value"] = rows.loc[0, "sql_value"]
    rows.loc[1, "powerbi_value"] = "99.99%"
    rows.to_csv(reconciliation.OUTPUT_FILE, index=False, encoding=reconciliation.ENCODING)

    assert reconciliation.build()["powerbi_value"].tolist() == rows["powerbi_value"].tolist()
    results = reconciliation.check()["result"]
    assert results[:3].tolist() == ["match", "MISMATCH", "not filled in"]
