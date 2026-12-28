"""Labels worked out from AMFI names and categories, shared by the ETL scripts."""

from __future__ import annotations

import csv
import re
import zlib
from functools import lru_cache
from pathlib import Path

CATEGORY_FILE = Path(__file__).resolve().parents[2] / "dbt" / "seeds" / "category_mapping.csv"
GARBLED_APOSTROPHE = "\u00e2\u0080\u0099"  # How older AMFI files spell the one in "Children's".
TICKER_KEY_START = 1_000_000_000  # Far above any AMFI code, and still fits a 32-bit integer.
TICKER_KEY_RANGE = 1_000_000_000
INDEX_OWNER = "NSE/BSE"
ETF_ASSET_CLASS = {"GOLDBEES.NS": "Gold", "LIQUIDBEES.NS": "Liquid"}
DEFAULT_ETF_ASSET_CLASS = "Equity"
ETF_AMC = {
    "BANKBEES": "Nippon India", "GOLDBEES": "Nippon India", "JUNIORBEES": "Nippon India",
    "LIQUIDBEES": "Nippon India", "NIFTYBEES": "Nippon India", "HDFCNIFTY": "HDFC",
    "ICICIB22": "ICICI Prudential", "MON100": "Motilal Oswal", "MONIFTY500": "Motilal Oswal",
    "SETFNIF50": "SBI", "SETFNIFBK": "SBI",
}
RISK_TIER_LIMITS: tuple[tuple[float, str], ...] = (
    (5, "Very Low"), (10, "Low"), (18, "Medium"), (30, "High"),
)
ASSET_GROUPS = {
    "Equity Scheme": "Equity", "ELSS": "Equity", "Growth": "Equity",
    "Debt Scheme": "Debt", "Income": "Debt", "Gilt": "Debt", "Money Market": "Debt",
    "Liquid": "Debt",
    "Hybrid Scheme": "Hybrid",
    "Solution Oriented Scheme": "Solution oriented",
    "Life Cycle Fund": "Solution oriented",
    "Gold": "Gold",
    "Index": "Benchmark index",
}
# These sub-categories decide the group, whatever the asset class says.
SUB_CATEGORY_GROUPS = {
    "Gold ETF": "Gold",
    "Index Funds": "Index funds and ETFs",
    "Other ETFs": "Index funds and ETFs",
    "FoF Domestic": "Fund of funds",
    "FoF Overseas": "Fund of funds",
}
# The first match wins, so "PSU Bank" is banking and not government companies.
SECTOR_PATTERNS: tuple[tuple[str, str], ...] = (
    ("Banking & finance", r"bank|financ|bfsi|capital markets?\b|insurance"),
    ("Healthcare", r"pharma|health|heathcare"),
    ("Technology", r"\bit\b|niftyit|tech|teck\b|digital|internet"),
    ("Defence", r"defence"),
    ("Real estate & housing", r"realty|housing"),
    ("Auto & transport", r"\bauto|\bev\b|transport"),
    ("Manufacturing", r"manufactur"),
    ("Infrastructure", r"infra|build india|t\.i\.g\.e\.r"),
    ("Energy & materials", r"energy|commodit|resources|metal|\boil\b|\bcomma\b"),
    ("Consumption", r"consum|fmcg|tourism"),
    ("Government companies", r"\bpsu\b|\bpse\b|cpse|bharat 22\b"),
)
BROAD_THEME = "Broad theme"
# Fund houses whose own name contains a sector word.
FUND_HOUSE_WORDS = re.compile(r"\bbank of india\b", re.IGNORECASE)
# Many index funds hold bonds of banks or government companies, not their shares.
DEBT_INDEX_WORDS = re.compile(r"ibx|sdl|gilt|g-?\s?sec|bond|debt|liquid|silver", re.IGNORECASE)

PLAN_SPLIT = re.compile(
    r"\s*[-–]\s*(Direct|Regular|Retail|Institutional|Growth|IDCW"
    r"|Dividend(?!\s+Yield)|Bonus)\b.*$",
    re.IGNORECASE,
)


def fund_key(scheme_code: str) -> int:
    """Turn a scheme code into a whole number that never changes between runs.

    Args:
        scheme_code: AMFI code or Yahoo ticker.

    Returns:
        The AMFI code itself, or a number made from the ticker's text.
    """
    if scheme_code.isdigit():
        return int(scheme_code)
    return TICKER_KEY_START + zlib.crc32(scheme_code.encode()) % TICKER_KEY_RANGE


def risk_tier(volatility: float | None) -> str | None:
    """Map 1Y volatility to the tier used by vw_risk_summary.

    Args:
        volatility: Annualised 1Y volatility in percent.

    Returns:
        Tier label, or None when volatility is missing.
    """
    if volatility is None or volatility != volatility:  # NaN is not equal to itself.
        return None
    for limit, label in RISK_TIER_LIMITS:
        if volatility < limit:
            return label
    return "Very High"


def split_category(raw: str) -> tuple[str, str | None]:
    """Split an AMFI category into asset class and sub-category.

    Args:
        raw: e.g. 'Open Ended Schemes(Debt Scheme - Gilt Fund)'.

    Returns:
        (asset class, sub-category).
    """
    match = re.search(r"\((.+)\)", raw or "")
    inner = match.group(1) if match else raw or "Other"
    parts = [part.strip() for part in inner.split(" - ", 1)]
    return parts[0], parts[1] if len(parts) > 1 else None


@lru_cache(maxsize=1)
def category_mapping() -> dict[str, tuple[str, str | None]]:
    """Read asset class and sub-category for every AMFI category, old and new.

    AMFI renamed its categories in 2026. The mapping gives both names the same labels, so
    a fund stays in its group and can be compared with its peers.
    """
    with CATEGORY_FILE.open(encoding="utf-8", newline="") as file:
        return {
            row["amfi_category"]: (row["asset_class"], row["sub_category"] or None)
            for row in csv.DictReader(file)
        }


def map_category(raw: str) -> tuple[str, str | None]:
    """Return the asset class and sub-category of an AMFI category.

    Args:
        raw: The category as AMFI writes it.

    Returns:
        (asset class, sub-category).

    Raises:
        ValueError: If the category is not in category_mapping.csv.
    """
    name = raw.replace(GARBLED_APOSTROPHE, "'")
    if name not in category_mapping():
        raise ValueError(f"{name!r} is a new AMFI category. Add it to {CATEGORY_FILE.name}.")
    return category_mapping()[name]


def asset_group(asset_class: str, sub_category: str | None) -> str:
    """Put a fund in one of eight plain groups for slicers and charts.

    AMFI's own labels overlap: "ELSS" is an old name for a kind of equity scheme, and
    "Other Scheme" mixes index funds, ETFs, gold and funds of funds.

    Args:
        asset_class: The first part of the AMFI category, or the ETF's class.
        sub_category: The second part, if any.

    Returns:
        The group name.

    Raises:
        ValueError: If the category is new, so it can't be grouped silently.
    """
    detail = " ".join((sub_category or "").split())
    if detail in SUB_CATEGORY_GROUPS:
        return SUB_CATEGORY_GROUPS[detail]
    if asset_class == "Equity" and detail == "ETF":
        return "Index funds and ETFs"
    if asset_class in ASSET_GROUPS:
        return ASSET_GROUPS[asset_class]
    raise ValueError(f"No asset group for {asset_class!r}, {sub_category!r}")


def sector(name: str, group: str, sub_category: str | None) -> str | None:
    """Return the sector a fund says it invests in, from its name.

    This is the fund's theme, not its holdings, which are not in the data.

    Args:
        name: Scheme name.
        group: Output of `asset_group`.
        sub_category: The second part of the AMFI category.

    Returns:
        The sector, "Broad theme" for thematic funds without one sector, or None for
        funds that are not sector funds.
    """
    thematic = group == "Equity" and "Thematic" in (sub_category or "")
    if not thematic and (group != "Index funds and ETFs" or DEBT_INDEX_WORDS.search(name)):
        return None
    text = FUND_HOUSE_WORDS.sub("", name).lower()
    for label, pattern in SECTOR_PATTERNS:
        if re.search(pattern, text):
            return label
    return BROAD_THEME if thematic else None


def plan_option(name: str) -> tuple[str, str | None]:
    """Parse plan and option from a scheme name.

    Args:
        name: AMFI scheme name.

    Returns:
        (plan type, option type).
    """
    low = name.lower()
    plan = "Direct" if "direct" in low else "Regular"
    # "Dividend Yield" is a kind of equity fund, not a payout option.
    if re.search(r"idcw|dividend(?!\s+yield)|income distribution", low):
        return plan, "IDCW"
    return plan, "Growth" if "growth" in low else None


def base_fund_name(name: str) -> str:
    """Drop the plan and option from the end of a scheme name.

    Args:
        name: e.g. 'HDFC Top 100 Fund - Direct Plan - Growth Option'.

    Returns:
        The fund's name, e.g. 'HDFC Top 100 Fund'.
    """
    return PLAN_SPLIT.split(name, maxsplit=1)[0].strip().rstrip("-– ").strip()


def plan_group(plan_type: str, sub_category: str | None) -> str:
    """Return the plan label used by the report's slicer.

    ETFs have no Direct or Regular plan, but AMFI names make them look Regular.

    Args:
        plan_type: "Direct", "Regular" or "ETF".
        sub_category: The second part of the AMFI category.

    Returns:
        "Direct", "Regular", "ETF" or "Index".
    """
    detail = sub_category or ""
    if detail == "Benchmark index":
        return "Index"
    return "ETF" if re.search(r"\bETFs?\b", detail) else plan_type


# Kept in capitals when an all-capital scheme name is calmed.
ACRONYMS = frozenset({"BFSI", "CPSE", "ELSS", "HSBC"})
# Words of up to three letters stay in capitals (SBI, ETF), except these.
SHORT_WORDS = frozenset(
    {"AGE", "AND", "BAL", "CAP", "IN", "LOW", "MID", "NEW", "NOV", "OF", "ONE", "SUN", "TAX"}
)


def short_fund_name(name: str) -> str:
    """Drop the plan and option from a scheme name, and calm all-capital names.

    Args:
        name: AMFI scheme name.

    Returns:
        A shorter name for display.
    """
    short = re.sub(r"[\s-]+(direct|growth)\b.*$", "", name, flags=re.IGNORECASE).strip()
    short = re.sub(r"\s+fund$", "", short, flags=re.IGNORECASE)
    if short.isupper():
        short = " ".join(
            word
            if word in ACRONYMS or (len(word) <= 3 and word not in SHORT_WORDS)
            else word.capitalize()
            for word in short.split()
        )
    return short


def fund_label(name: str, group: str) -> str:
    """Return a short name for tables that still tells the two plans apart.

    Args:
        name: Scheme name.
        group: Output of `plan_group`.

    Returns:
        The short name, with " (Regular)" added for Regular plans.
    """
    short = re.sub(r"\s*\(formerly known as.*$", "", short_fund_name(name), flags=re.IGNORECASE)
    # Only a trailing "Regular Plan" goes, so "Regular Savings Fund" keeps its name.
    short = re.sub(r"[\s\-–(]+(regular|direct)(\s+plan)?[\s\-–)]*$", "", short, flags=re.IGNORECASE)
    short = short_fund_name(short)
    return f"{short} (Regular)" if group == "Regular" else short
