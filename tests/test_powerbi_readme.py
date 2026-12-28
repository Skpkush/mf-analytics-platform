"""Check that the README shows the Power BI report as it is now."""

from __future__ import annotations

import json
import re

import pandas as pd
import pytest

from scripts.analysis.powerbi_reconciliation import run_sql
from scripts.analytics import build_metrics_manifest as manifest

ROOT = manifest.PROJECT_ROOT
ARCHITECTURE = ROOT / "docs" / "architecture" / "architecture.md"
VIDEO_SCRIPT = ROOT / "docs" / "powerbi" / "demo_video_script.md"


@pytest.fixture(scope="module")
def readme() -> str:
    return manifest.README_FILE.read_text(encoding="utf-8")


def _page_names() -> list[str]:
    folder = manifest.REPORT_PAGES_DIR
    order = json.loads((folder / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    pages = [json.loads((folder / name / "page.json").read_text("utf-8")) for name in order]
    return [p["displayName"] for p in pages if p.get("visibility") != manifest.HIDDEN_PAGE]


def test_readme_lists_every_page_in_order(readme: str) -> None:
    assert re.findall(r"^\d\. \*\*(.+?)\*\*: ", readme, flags=re.MULTILINE) == _page_names()


def test_every_page_has_a_screenshot(readme: str) -> None:
    for number, name in enumerate(_page_names(), start=1):
        picture = f"docs/screenshots/powerbi_{number}_{name.lower().replace(' ', '_')}.png"
        assert f"[![{name}]({picture})]" in readme
        assert (ROOT / picture).exists()


def test_every_local_link_in_the_readme_works(readme: str) -> None:
    links = re.findall(r"\]\((?!https?://|#)([^)]+)\)", readme)
    missing = [x for x in links if not (ROOT / x.split("#")[0].replace("%20", " ")).exists()]
    assert missing == []


def test_page_and_measure_counts_agree(readme: str) -> None:
    build = manifest.build_counts()
    pages, measures = build["powerbi_pages"], build["dax_measures"]
    assert f"{pages} pages, {measures} DAX measures, row-level security" in readme
    assert f"{pages}-page report" in readme
    text = ARCHITECTURE.read_text(encoding="utf-8")
    assert f"{pages} (Summary" in text
    assert f"{measures} DAX measures" in text


def test_fund_count_matches_the_report() -> None:
    rows = run_sql()
    card = rows[(rows["choice"] == "All three plans") & (rows["card"] == "Funds counted")]
    assert manifest.powerbi_fund_counts()["funds"] == card["value"].item()


def test_video_script_numbers_match_the_report() -> None:
    script = VIDEO_SCRIPT.read_text(encoding="utf-8")
    saved = pd.read_csv(ROOT / "docs" / "powerbi" / "reconciliation.csv", dtype=str)
    opening = saved[saved["choice"].str.contains("As opened|No filter")]
    # Values read from the report must equal these: test_powerbi_reconciliation.py checks that.
    shown = opening.set_index(["page", "card"])["sql_value"]
    for page, card in [
        ("Summary", "Equity funds that beat the Nifty, 5Y"),
        ("Summary", "Healthcare funds, 3Y return a year"),
        ("Summary", "Technology funds, 3Y return a year"),
        ("Risk", "Middle equity fund, worst fall"),
        ("Risk", "Nifty 50, worst fall"),
        ("Cost", "Extra a year from Direct, 3Y"),
        ("Cost", "Extra on ₹1 lakh after 5 years"),
    ]:
        assert shown[page, card].strip("-%") in script
