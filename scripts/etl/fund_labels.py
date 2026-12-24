"""Labels worked out from AMFI names and categories, shared by the ETL scripts."""

from __future__ import annotations

import re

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
PLAN_SPLIT = re.compile(
    r"\s*[-–]\s*(Direct|Regular|Retail|Institutional|Growth|IDCW"
    r"|Dividend(?!\s+Yield)|Bonus)\b.*$",
    re.IGNORECASE,
)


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
        short = " ".join(w if len(w) <= 3 else w.capitalize() for w in short.split())
    return short
