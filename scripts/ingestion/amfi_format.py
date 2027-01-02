"""Read AMFI's NAV files, in the layout used until mid-2026 and the one used since.

AMFI moved the plan and option out of the scheme name into their own columns. Columns are
found by their header, so a new order is fine, but a missing or unknown column stops the
run. The old code assumed fixed positions and quietly returned no funds.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

import pandas as pd

# Header text without spaces and punctuation -> our column name.
COLUMNS = {
    "schemecode": "scheme_code",
    "schemename": "amfi_name",
    "plan": "amfi_plan",
    "option": "amfi_option",
    "isindivpayoutisingrowth": "isin_div_payout",
    "isindivreinvestment": "isin_div_reinvestment",
    "netassetvalue": "nav",
    "date": "date",
    "repurchaseprice": "repurchase_price",
    "saleprice": "sale_price",
}
REQUIRED = {"scheme_code", "amfi_name", "nav", "date"}
MAX_BAD_ROW_SHARE = 0.01  # More unreadable rows than this means the layout changed.
SECTION = re.compile(r"(open ended|close ended|interval fund) schemes\s*\(", re.IGNORECASE)

# The option is a payout, or something else that can't be compared, if any of these appear.
# AMFI also types IDCW as ICDW. "Dividend Yield" is a kind of equity fund.
NOT_GROWTH = re.compile(
    r"idcw|icdw|dividend(?!\s+yield)|payout|reinvest|income\s+(cum\s+)?distribution"
    r"|bonus|unclaimed",
    re.IGNORECASE,
)
GROWTH = re.compile(r"growth", re.IGNORECASE)
ETF_SECTION = re.compile(r"\bETFs?\b")
PLAN = re.compile(r"\b(direct|regular)\b", re.IGNORECASE)
# Some options end with a stray plan, such as "Payout ... option- Direct" on a Regular plan.
STRAY_PLAN = re.compile(r"\s*-\s*(direct|regular)(\s+plan)?\s*$", re.IGNORECASE)
# A note that the fund once split off bad debt. The fund itself is a normal one, unlike a
# "Segregated Portfolio", which is the bad debt.
SEGREGATED_NOTE = re.compile(
    r"\s*\((existing number|number|no\.?|the scheme has)\b[^)]*segregated[^)]*\)", re.IGNORECASE
)
SEGREGATED = re.compile(r"segregated", re.IGNORECASE)


class AmfiFormatError(ValueError):
    """AMFI's file does not look like either known layout."""


def read_rows(text: str) -> pd.DataFrame:
    """Turn an AMFI file into a table of text, one row per NAV.

    Args:
        text: The downloaded file.

    Returns:
        The file's columns under our names, plus `section` (the category) and `fund_house`.

    Raises:
        AmfiFormatError: If the header or too many rows can't be read.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or ";" not in lines[0]:
        start = lines[0][:80] if lines else "an empty file"
        raise AmfiFormatError(f"AMFI did not send a NAV file. It starts with: {start}")
    found = [re.sub(r"[^a-z]", "", name.lower()) for name in lines[0].split(";")]
    unknown = [name for name in found if name not in COLUMNS]
    names = [COLUMNS.get(name, name) for name in found]
    missing = sorted(REQUIRED - set(names))
    if unknown or missing or len(set(names)) != len(names):
        raise AmfiFormatError(
            f"AMFI changed its columns. Unknown: {unknown}. Missing: {missing}. "
            f"Header: {lines[0]}"
        )
    rows, bad, section, fund_house = [], 0, "", ""
    for line in lines[1:]:
        if ";" not in line:
            if SECTION.match(line):
                section = line
            else:
                fund_house = line
            continue
        parts = [part.strip() for part in line.split(";")]
        if len(parts) != len(names):
            bad += 1
            continue
        rows.append([*parts, section, fund_house])
    table = pd.DataFrame(rows, columns=[*names, "section", "fund_house"], dtype=object)
    dates = pd.to_datetime(table["date"], format="%d-%b-%Y", errors="coerce")
    bad += int(dates.isna().sum())
    if not rows or bad / (len(rows) + bad) > MAX_BAD_ROW_SHARE:
        raise AmfiFormatError(f"{bad:,} of {len(rows) + bad:,} AMFI rows can't be read.")
    # "N.A." means that no NAV was published, so those rows are dropped.
    table["nav"] = pd.to_numeric(table["nav"], errors="coerce")
    table["date"] = dates
    for column in ("amfi_plan", "amfi_option", "isin_div_payout", "isin_div_reinvestment"):
        if column not in table:
            table[column] = ""
    return table[table["nav"].notna() & table["date"].notna()].reset_index(drop=True)


def _plan(name: str) -> str | None:
    """Return the first plan written in a name, in lower case."""
    match = PLAN.search(name)
    return match.group(1).lower() if match else None


def _option(name: str) -> str | None:
    """Return "payout", "growth" or None. "Growth Plan - Bonus" is not growth."""
    if NOT_GROWTH.search(name):
        return "payout"
    return "growth" if GROWTH.search(name) else None


def full_name(name: str, plan: str, option: str, earlier: str | None = None) -> str:
    """Write the scheme name with its plan and option, as AMFI did before.

    A scheme code always belongs to one plan and one option. Some of AMFI's new columns
    are empty or wrong: an unclaimed dividend pool is marked "Growth". So the earlier name
    is kept when it states a plan, an option or a segregated portfolio that the new
    columns don't confirm.

    Args:
        name: Scheme name.
        plan: AMFI's plan column, empty in the old layout.
        option: AMFI's option column, empty in the old layout.
        earlier: Full name of the same scheme code in our last file, if any.

    Returns:
        The full name.
    """
    parts = [SEGREGATED_NOTE.sub("", name).strip()]
    parts += [
        part.strip() for part in (plan, STRAY_PLAN.sub("", option)) if part.strip(" -")
    ]
    # AMFI mixes curly quotes and long dashes with the plain ones.
    new = " - ".join(parts).replace("\u2019", "'").replace("\u2013", "-")
    if not earlier:
        return new
    plan_lost = _plan(earlier) not in (None, _plan(new))
    option_lost = _option(earlier) not in (None, _option(new))
    side_pocket_lost = bool(SEGREGATED.search(earlier)) and not SEGREGATED.search(new)
    return earlier if plan_lost or option_lost or side_pocket_lost else new


def add_full_names(table: pd.DataFrame, earlier: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Add `scheme_name`, the name that all label rules read.

    An ETF has no plan or option, but fund houses fill AMFI's columns anyway: SBI marks its
    ETFs "Regular Plan, IDCW". So an ETF keeps its plain name. Only the payout option of an
    ETF we have not seen before is added, which leaves it out of comparisons.

    Args:
        table: Output of `read_rows`.
        earlier: Scheme code to full name, from our last file.

    Returns:
        The table with `scheme_name` added.
    """
    known = earlier or {}
    names = []
    for code, name, plan, option, section in zip(
        table["scheme_code"], table["amfi_name"], table["amfi_plan"], table["amfi_option"],
        table["section"], strict=True,
    ):
        if ETF_SECTION.search(section):
            plan = ""
            option = option if code not in known and _option(option) == "payout" else ""
        names.append(full_name(name, plan, option, known.get(code)))
    return table.assign(scheme_name=names)
