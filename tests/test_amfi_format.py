"""Check that both of AMFI's file layouts are read, and that a third one is refused."""

from __future__ import annotations

import pandas as pd
import pytest

from scripts.ingestion.amfi_format import AmfiFormatError, full_name, read_rows
from scripts.ingestion.fetch_amfi_nav import parse_amfi_historical_text, parse_amfi_text

OLD_CURRENT = """Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;\
Scheme Name;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - Large Cap Fund)

Test Mutual Fund

101;INF1;-;Test Large Cap Fund - Direct Plan - Growth;31.4089;29-May-2026
102;INF2;INF3;Test Large Cap Fund - Regular Plan - IDCW;N.A.;29-May-2026
"""
NEW_CURRENT = """Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;\
Scheme Name;Plan;Option;Net Asset Value;Date

Open Ended Schemes(Children\u2019s Fund - Childrens' Fund)

Test Mutual Fund

101;INF1;-;Test Children\u2019s Fund;Direct Plan;Growth Option;31.4089;24-Dec-2026
103;INF4;-;Test Nifty ETF;;;12.5;24-Dec-2026
"""
OLD_HISTORY = """Scheme Code;Scheme Name;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;\
Net Asset Value;Repurchase Price;Sale Price;Date

Open Ended Schemes ( Equity Scheme - Large Cap Fund )

Test Mutual Fund
101;Test Large Cap Fund - Direct Plan - Growth;INF1;;31.4;;;28-May-2026
"""
NEW_HISTORY = """Scheme Code;Scheme Name;Plan;Option;ISIN Div Payout/ISIN Growth;\
ISIN Div Reinvestment;Net Asset Value;Date

Open Ended Schemes ( Equity Scheme - Large Cap Fund )

Test Mutual Fund
101;Test Large Cap Fund;Direct Plan;Growth;INF1;;31.4;28-May-2026
"""


def test_old_current_file() -> None:
    """The plan and option are part of the name, and a missing NAV is dropped."""
    table = parse_amfi_text(OLD_CURRENT)
    assert table["scheme_code"].tolist() == ["101"]
    row = table.iloc[0]
    assert row["scheme_name"] == "Test Large Cap Fund - Direct Plan - Growth"
    assert row["scheme_type"] == "Open Ended Schemes(Equity Scheme - Large Cap Fund)"
    assert (row["amc"], row["nav"]) == ("Test Mutual Fund", 31.4089)
    assert row["date"] == pd.Timestamp("2026-05-29")


def test_new_current_file() -> None:
    """The plan and option come back into the name, and AMFI's own text is kept."""
    table = parse_amfi_text(NEW_CURRENT).set_index("scheme_code")
    assert table.loc["101", "scheme_name"] == "Test Children's Fund - Direct Plan - Growth Option"
    category = "Open Ended Schemes(Children's Fund - Childrens' Fund)"
    assert table.loc["101", "scheme_type"] == category
    assert table.loc["101", "amfi_plan"] == "Direct Plan"
    assert table.loc["101", "nav"] == 31.4089
    assert table.loc["103", "scheme_name"] == "Test Nifty ETF"


def test_etfs_ignore_the_plan_and_option_columns() -> None:
    """SBI marks its ETFs as IDCW, which would drop them from the comparisons."""
    text = NEW_CURRENT.replace(
        "Children\u2019s Fund - Childrens' Fund", "Exchange Traded Funds (ETFs) - Equity ETF"
    ).replace("ETF;;;", "ETF;Regular Plan;IDCW;")

    def name(earlier: dict[str, str]) -> str:
        return parse_amfi_text(text, earlier).set_index("scheme_code").loc["103", "scheme_name"]

    assert name({"103": "Test Nifty ETF"}) == "Test Nifty ETF"
    assert name({"103": "Test Liquid ETF - Daily IDCW"}) == "Test Liquid ETF - Daily IDCW"
    assert name({}) == "Test Nifty ETF - IDCW"


def test_both_history_files_give_the_same_rows() -> None:
    """New rows can be added below the old ones."""
    columns = ["scheme_code", "scheme_name", "nav", "date", "amc", "scheme_type"]
    old, new = (parse_amfi_historical_text(text)[columns] for text in (OLD_HISTORY, NEW_HISTORY))
    pd.testing.assert_frame_equal(old, new)
    assert new.loc[0, "scheme_type"] == "Test Mutual Fund"


@pytest.mark.parametrize(("text", "message"), [
    ("", "empty file"),
    ("<!DOCTYPE html>\n<html>", "did not send a NAV file"),
    (NEW_CURRENT.replace(";Plan;", ";Class;"), "Unknown: \\['class'\\]"),
    (NEW_CURRENT.replace("Net Asset Value;", ""), "Missing: \\['nav'\\]"),
    (NEW_CURRENT.replace("24-Dec-2026", "2026-12-24"), "can't be read"),
    (NEW_CURRENT.replace(";12.5;", ";12.5;extra;"), "can't be read"),
    (NEW_CURRENT.split("\n")[0], "can't be read"),
], ids=["empty", "web page", "new column", "no NAV", "new date style", "extra value", "no rows"])
def test_a_changed_file_stops_the_run(text: str, message: str) -> None:
    """The old code returned no funds here, without an error."""
    with pytest.raises(AmfiFormatError, match=message):
        read_rows(text)


@pytest.mark.parametrize(("name", "plan", "option", "earlier", "expected"), [
    ("A Fund", "Direct Plan", "Growth", "A Fund - Direct Growth", "A Fund - Direct Plan - Growth"),
    ("B Fund New", "Regular Plan", "IDCW", "B Fund-Regular-IDCW",
     "B Fund New - Regular Plan - IDCW"),
    ("C Fund", "Regular Plan", "Growth", "C Fund - Regular Plan", "C Fund - Regular Plan - Growth"),
    # AMFI marks these payout and unclaimed plans as growth.
    ("D Gilt Fund", "Regular Plan", "Growth", "D Gilt Fund - IDCW Plan", "D Gilt Fund - IDCW Plan"),
    ("E Liquid Fund", "Direct Plan", "Growth", "E Liquid Fund - Unclaimed Redemption",
     "E Liquid Fund - Unclaimed Redemption"),
    ("F Fund", "Direct Plan", "Growth", "F Fund - Direct Growth Plan - Bonus",
     "F Fund - Direct Growth Plan - Bonus"),
    # AMFI left the columns empty, so the plan would be lost.
    ("G Fund", "", "", "G Fund - Direct Plan - Growth", "G Fund - Direct Plan - Growth"),
    ("H Fund", "Regular Plan", "Growth", "H Fund - Segregated Portfolio 1 - Regular - Growth",
     "H Fund - Segregated Portfolio 1 - Regular - Growth"),
    ("I Fund (Existing Number of Segregated Portfolios - 1)", "Direct Plan", "Growth",
     "I Fund - Direct - Growth", "I Fund - Direct Plan - Growth"),
    ("J Fund", "Regular Plan", "Payout of IDCW option- Direct", None,
     "J Fund - Regular Plan - Payout of IDCW option"),
    ("K Dividend Yield Fund", "Direct Plan", "Growth", "K Dividend Yield Fund - Direct - Growth",
     "K Dividend Yield Fund - Direct Plan - Growth"),
    ("L Fund - Direct Plan - Growth", "", "", None, "L Fund - Direct Plan - Growth"),
    ("M Plan \u2013 Series 1", "", "", None, "M Plan - Series 1"),
])
def test_full_name(name: str, plan: str, option: str, earlier: str | None, expected: str) -> None:
    """The earlier name wins when AMFI's columns contradict it or are empty."""
    assert full_name(name, plan, option, earlier) == expected
