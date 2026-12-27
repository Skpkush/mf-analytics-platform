"""SYNTHETIC investor details, drawn from a fixed seed. No real people."""

import sys
from pathlib import Path


def model(dbt, session):  # noqa: ANN001, ANN201 - dbt sets this signature.
    """Give each synthetic investor id the same made-up details on every run."""
    dbt.config(materialized="table")
    sys.path.insert(0, str(Path.cwd().parent))  # dbt runs inside its own folder.
    from scripts.etl.synthetic_investors import synthetic_investors

    trades = dbt.ref("stg_demo__transactions").df()
    return synthetic_investors(sorted(trades["investor_id"].unique()))
