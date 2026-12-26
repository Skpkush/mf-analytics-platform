"""Check that no Power BI measure holds a typed-in result.

A measure may use 0 and 1 for logic. Any other number, and any text with a digit in it,
must be listed here with a reason. A new one fails the test until someone has looked at it.
"""

from __future__ import annotations

import re

import pytest

from scripts.analytics.build_metrics_manifest import MEASURES_FILE

LOGIC_NUMBERS = {"0", "1"}

# Settings, not results.
ALLOWED_NUMBERS: dict[str, set[str]] = {
    "Growth of 100": {"100"},  # the chart's starting value
    "Growth of 100 (Nifty 50)": {"100"},
    "Middle Fund Growth of 100": {"59", "100"},  # 59 months back gives 60 month-ends
    "Nifty 50 Growth of 100 (Same Start)": {"59", "100"},
    "Chosen Metric": {"2", "3", "4", "5"},  # positions in the metric list
    "Extra on 1 Lakh After 5Y": {"100000", "5"},  # 1 lakh rupees for 5 years
    "Plan Gap 3Y (5+ Pairs)": {"5"},  # fewest fund pairs worth showing
    "Fund Headline": {"100"},  # turns a decimal into points
}

ALLOWED_TEXT: dict[str, set[str]] = {
    "Chosen Metric": {"0.00;-0.00;0.00", "0.0%;-0.0%;0.0%"},  # number formats
    "Fund Headline": {
        " has no 3-year return yet",
        " the Nifty 50 by ",
        " points a year over 3 years",
        "0.0",
    },
    "Category Text 3Y Return": {"0.0%"},
    "Category Text Worst Fall": {"0.0%"},
    "Category Text Volatility": {"0.0%"},
}

PROPERTY = re.compile(
    r"^\t\t(?:formatString|displayFolder|lineageTag|isHidden|annotation)\b.*$", re.M
)
NUMBER = re.compile(r"(?<![\w.])\.?\d[\d.]*(?:[eE][+-]?\d+)?")


def _measures(model: str) -> dict[str, str]:
    """Return each measure's DAX, with any format formula and without its other settings."""
    blocks = re.split(r"^\t(?=measure |column |partition )", model, flags=re.M)
    found = {}
    for block in blocks:
        match = re.match(r"measure '?(.+?)'? =(.*)", block, flags=re.S)
        if match:
            code = re.sub(r"//.*", "", match[2])
            found[match[1]] = PROPERTY.sub("", code)
    return found


def _numbers_and_text(code: str) -> tuple[set[str], set[str]]:
    """Return the numbers, and the texts holding a digit, that are typed into some DAX."""
    texts = {text for text in re.findall(r'"([^"]*)"', code) if re.search(r"\d", text)}
    # Drop texts, [columns and measures] and 'table names', which may hold digits.
    bare = re.sub(r"\"[^\"]*\"|\[[^\]]*\]|'[^']*'", " ", code)
    return set(NUMBER.findall(bare)) - LOGIC_NUMBERS, texts


def _unlisted(model: str) -> dict[str, tuple[set[str], set[str]]]:
    """Return the measures whose numbers or texts differ from the lists above."""
    wrong = {}
    for name, code in _measures(model).items():
        found = _numbers_and_text(code)
        if found != (ALLOWED_NUMBERS.get(name, set()), ALLOWED_TEXT.get(name, set())):
            wrong[name] = found
    return wrong


@pytest.fixture(scope="module")
def model() -> str:
    return MEASURES_FILE.read_text(encoding="utf-8")


def test_every_measure_is_read(model: str) -> None:
    names = _measures(model)
    assert len(names) == model.count("\n\tmeasure ")
    assert set(ALLOWED_NUMBERS) | set(ALLOWED_TEXT) <= set(names)


def test_no_measure_has_an_unlisted_number(model: str) -> None:
    assert _unlisted(model) == {}


@pytest.mark.parametrize("typed", ["0.1489", ".25", "4961", "1e5", '"12.3% YoY"'])
def test_a_typed_in_result_is_caught(model: str, typed: str) -> None:
    """The old report fell back to the text "12.3% YoY" when it had no data."""
    start = "\tmeasure 'Fund Count' =\n"
    assert start in model
    changed = model.replace(start, f"{start}\t\t\t{typed} +\n")
    assert set(_unlisted(changed)) == {"Fund Count"}
