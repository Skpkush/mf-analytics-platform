"""Short names, plans, sectors and groups for every fund.

These are word rules that are hard to read in SQL, so they stay in the tested module
scripts/etl/fund_labels.py, and this model only calls it.
"""

import sys
from pathlib import Path

import pandas as pd


def model(dbt, session):  # noqa: ANN001, ANN201 - dbt sets this signature.
    """Label each fund in int_fund_list."""
    dbt.config(materialized="table")
    sys.path.insert(0, str(Path.cwd().parent))  # dbt runs inside its own folder.
    from scripts.etl import fund_labels as rules

    mapping = {
        row.amfi_category: (row.asset_class, row.sub_category if row.sub_category else None)
        for row in dbt.ref("category_mapping").df().replace({float("nan"): None}).itertuples()
    }
    rows = []
    for fund in dbt.ref("int_fund_list").df().itertuples():
        name = fund.scheme_name
        if fund.source == "amfi":
            asset_class, detail = mapping[fund.amfi_category]
            base, (plan, option) = rules.base_fund_name(name), rules.plan_option(name)
            owner = fund.amc.replace(" Mutual Fund", "")
            company = fund.amc
        elif fund.source == "yahoo_benchmark":
            asset_class, detail = "Index", "Benchmark index"
            base, plan, option = name, "ETF", None
            owner = company = rules.INDEX_OWNER
        else:
            asset_class = rules.ETF_ASSET_CLASS.get(
                fund.scheme_code, rules.DEFAULT_ETF_ASSET_CLASS
            )
            detail, base, plan, option = "ETF", name, "ETF", None
            owner = rules.ETF_AMC[fund.scheme_code.removesuffix(".NS")]
            company = f"{owner} Mutual Fund"
        group = rules.asset_group(asset_class, detail)
        plan_group = rules.plan_group(plan, detail)
        rows.append({
            "scheme_code": fund.scheme_code,
            "fund_key": rules.fund_key(fund.scheme_code),
            "base_fund_name": base,
            "short_name": rules.short_fund_name(name),
            "fund_label": rules.fund_label(name, plan_group),
            "amc_name": company,
            "amc_short_name": owner,
            "asset_group": group,
            "asset_class": asset_class,
            "sub_category": detail,
            "sector": rules.sector(base, group, detail),
            "plan_type": plan,
            "plan_group": plan_group,
            "option_type": option,
        })
    return pd.DataFrame(rows)
