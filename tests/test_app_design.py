"""Check the menu, the shared page elements and the Overview numbers."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parents[1] / "streamlit"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from utils import charts, db, snapshot, ui  # noqa: E402

PAGES = sorted((APP_DIR / "views").glob("*.py"))
TIMEOUT_SECONDS = 60
LIQUID_FUND = "LIQUIDBEES.NS"


@pytest.fixture(autouse=True)
def snapshot_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the files in the repo, whatever the local settings say."""
    monkeypatch.delenv(db.USE_DATABASE_KEY, raising=False)
    monkeypatch.setattr(db, "_secrets_top_level_keys", lambda: None)


def _open(path: Path) -> AppTest:
    app = AppTest.from_file(str(path), default_timeout=TIMEOUT_SECONDS).run()
    assert not app.exception
    return app


def test_menu_links_to_every_page() -> None:
    menu = runpy.run_path(str(APP_DIR / "app.py"))["MENU"]
    linked = [APP_DIR / page[0] for group in menu.values() for page in group]
    assert sorted(linked) == PAGES


def test_streamlit_does_not_add_its_own_menu() -> None:
    assert len(PAGES) == 6
    assert not (APP_DIR / "pages").exists()


def test_overview_numbers_match_the_saved_results() -> None:
    app = _open(APP_DIR / "app.py")
    summary, uni = snapshot.shortlist_summary(), snapshot.manifest()["universe"]
    text = " ".join(block.value for block in app.markdown)
    assert str(summary["funnel"]["direct_growth_schemes"]) in text
    assert f"{summary['walk_forward']['shortlist_drawdown_pct']:.1f}%" in text
    assert f"{summary['walk_forward']['peer_return_pct']:.2f}%" in text
    assert app.metric[0].value == f"{uni['schemes_live']:,}"
    table = app.dataframe[0].value
    assert list(table["3Y return"]) == pytest.approx(list(snapshot.shortlist()["cagr"] * 100))


@pytest.mark.parametrize("page", [APP_DIR / "app.py", *PAGES], ids=lambda path: path.stem)
def test_tables_have_readable_headings(page: Path) -> None:
    for table in _open(page).dataframe:
        raw = {name for name in table.value.columns if "_" in name}
        assert raw <= set(ui.TABLE_COLUMNS), "a raw column name has no heading"


def test_liquid_ratios_are_hidden_but_not_changed() -> None:
    perf = snapshot.fund_performance()
    before = perf.copy()
    shown = ui.without_meaningless_ratios(perf).set_index("scheme_code")
    assert np.isnan(shown.loc[LIQUID_FUND, "sharpe_ratio"])
    assert np.isnan(shown.loc[LIQUID_FUND, "sortino_ratio"])
    others = perf.set_index("scheme_code")["sharpe_ratio"].drop(LIQUID_FUND)
    pd.testing.assert_series_equal(shown["sharpe_ratio"].drop(LIQUID_FUND), others)
    pd.testing.assert_frame_equal(perf, before)


def test_risk_page_names_the_funds_without_risk_figures() -> None:
    app = _open(APP_DIR / "views" / "03_Risk_Dashboard.py")
    perf = snapshot.fund_performance()
    notes = " ".join(caption.value for caption in app.caption)
    for name in perf.loc[perf["std_dev_1y"].isna(), "fund_name"]:
        assert name in notes


def test_portfolio_with_a_liquid_fund_shows_no_sharpe() -> None:
    app = _open(APP_DIR / "views" / "05_Portfolio_Analyzer.py")
    app.multiselect[0].set_value([LIQUID_FUND, "GOLDBEES.NS"]).run()
    assert not app.exception
    assert {m.label: m.value for m in app.metric}["Sharpe"] == ui.NO_VALUE


def test_portfolio_does_not_ignore_a_fund_without_a_1y_return() -> None:
    app = _open(APP_DIR / "views" / "05_Portfolio_Analyzer.py")
    app.multiselect[0].set_value(["SETFNIF50.NS", "GOLDBEES.NS"]).run()
    assert not app.exception
    shown = {m.label: m.value for m in app.metric}
    assert {shown[name] for name in ("1Y return", "Volatility", "Sharpe")} == {ui.NO_VALUE}
    assert shown["Beta"] != ui.NO_VALUE
    assert any("SBI ETF Nifty 50" in caption.value for caption in app.caption)


@pytest.mark.parametrize("profile", ["Conservative", "Moderate", "Aggressive"])
def test_sip_fund_lists_open(profile: str) -> None:
    app = _open(APP_DIR / "views" / "04_SIP_Calculator.py")
    app.segmented_control[0].set_value(profile).run()
    assert not app.exception
    assert "fund_name" in app.dataframe[1].value


@pytest.mark.parametrize(
    ("amount", "text"),
    [(0, "₹0"), (999, "₹999"), (1000, "₹1,000"), (100_000, "₹1,00,000"),
     (5_045_760.4, "₹50,45,760"), (123_456_789, "₹12,34,56,789"), (-1500, "-₹1,500")],
)
def test_rupees_use_indian_grouping(amount: float, text: str) -> None:
    assert ui.rupees(amount) == text


@pytest.mark.parametrize(
    ("name", "short"),
    [
        ("SBI MULTI ASSET ALLOCATION FUND - DIRECT PLAN - GROWTH", "SBI Multi Asset Allocation"),
        ("Franklin India Balanced Advantage Fund- Growth- Direct",
         "Franklin India Balanced Advantage"),
        ("DSP Regular Savings Fund - Direct Plan - Growth", "DSP Regular Savings"),
    ],
)
def test_short_fund_name(name: str, short: str) -> None:
    assert ui.short_fund_name(name) == short


def test_missing_number_is_labelled() -> None:
    assert ui.number(None) == ui.number(float("nan"), "%") == ui.NO_VALUE
    assert ui.number(-1.234, "%", 1) == "-1.2%"


def test_untitled_chart_does_not_style_a_title() -> None:
    history = pd.DataFrame({"date": pd.date_range("2024-01-01", periods=2), "nav": [1.0, 2.0]})
    assert charts.nav_line_chart(history).layout.title.to_plotly_json() == {}


def test_each_asset_class_has_a_colour() -> None:
    classes = set(snapshot.fund_performance()["asset_class"])
    assert classes <= set(charts.ASSET_COLORS)
    assert classes <= set(charts.ASSET_SYMBOLS)
