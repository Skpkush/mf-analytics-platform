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
PLAN_SPLIT = re.compile(
    r"\s*[-–]\s*(Direct|Regular|Retail|Institutional|Growth|IDCW|Dividend|Bonus)\b.*$",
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


def plan_option(name: str) -> tuple[str, str | None]:
    """Parse plan and option from a scheme name.

    Args:
        name: AMFI scheme name.

    Returns:
        (plan type, option type).
    """
    low = name.lower()
    plan = "Direct" if "direct" in low else "Regular"
    if re.search(r"idcw|dividend", low):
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
