"""Check that dbt stops on a changed column and never loses the category history.

Skipped when dbt is not installed.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
import pytest

from tests.dbt_helpers import Project, find_dbt

pytestmark = pytest.mark.skipif(find_dbt() is None, reason="dbt is not installed")

LARGE = "Open Ended Schemes(Equity Scheme - Large Cap Fund)"
FLEXI = "Open Ended Schemes(Equity Scheme - Flexi Cap Fund)"

SNAPSHOT_ONLY = (
    "-s", "stg_amfi__schemes", "snap_fund_category", "--exclude-resource-type", "test",
)


def _save_schemes(project: Project, day: int, categories: dict[str, str]) -> None:
    pd.DataFrame({
        "scheme_code": list(categories), "scheme_name": [f"Fund {code}" for code in categories],
        "amc": "Test AMC", "scheme_type": list(categories.values()),
        "date": pd.Timestamp("2024-03-01"), "nav": 10.0,
    }).to_parquet(project.data / "raw" / f"amfi_nav_current_2024030{day}.parquet")


def test_category_history_survives_a_deleted_database(tmp_path: Path) -> None:
    """A moved fund gets a second row, even when the database was deleted in between."""
    project = Project(tmp_path)
    (project.data / "snapshots").mkdir()
    _save_schemes(project, 1, {"1": LARGE, "2": LARGE})
    done = project.dbt_command("build", *SNAPSHOT_ONLY)
    assert done.returncode == 0, done.stdout
    done = project.dbt_command(
        "run-operation", "save_snapshot",
        "--args", "{name: snap_fund_category, folder: ../data}",
    )
    assert done.returncode == 0, done.stdout

    project.database.unlink()
    _save_schemes(project, 2, {"1": LARGE, "2": FLEXI})
    done = project.dbt_command("build", *SNAPSHOT_ONLY)
    assert done.returncode == 0, done.stdout
    with duckdb.connect(str(project.database), read_only=True) as connection:
        rows = connection.execute(
            "SELECT scheme_code, amfi_category, dbt_valid_to IS NULL "
            "FROM snapshots.snap_fund_category ORDER BY scheme_code, dbt_valid_from"
        ).fetchall()
    assert rows == [("1", LARGE, True), ("2", LARGE, False), ("2", FLEXI, True)]


def test_changed_columns_stop_the_build(tmp_path: Path) -> None:
    """Power BI and the app rely on these names and types."""
    project = Project(tmp_path)
    model = project.dbt / "models" / "marts" / "dim_date.sql"
    text = model.read_text(encoding="utf-8")
    for old, new in (
        ("AS month_label", "AS month_name"), ("AS INTEGER) AS year", "AS BIGINT) AS year"),
    ):
        assert old in text
        text = text.replace(old, new)
    model.write_text(text, encoding="utf-8")
    done = project.dbt_command("build", "-s", "dim_date")
    assert done.returncode != 0
    assert "contract" in done.stdout
    for column in ("month_label", "month_name", "BIGINT"):
        assert column in done.stdout
