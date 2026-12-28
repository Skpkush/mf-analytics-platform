"""Check that dbt's own tests pass on good tables and catch bad ones.

The published tables are loaded into a copy of the project. Then each kind of rule is
broken once, to show that the matching test fails. Skipped when dbt is not installed.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from tests.dbt_helpers import ROOT, Project, find_dbt

pytestmark = pytest.mark.skipif(find_dbt() is None, reason="dbt is not installed")

# Small versions of the earlier tables that the large-move rules read.
MOVES = """
    CREATE SCHEMA intermediate;
    CREATE TABLE intermediate.int_nav_adjusted AS
        SELECT code AS scheme_code, DATE '2026-05-01' + day::INTEGER AS nav_date, 100.0 AS nav_adj
        FROM (VALUES ('real'), ('excluded'), ('new'), ('compared')) AS funds (code)
        CROSS JOIN GENERATE_SERIES(0, 5) AS days (day);
    UPDATE intermediate.int_nav_adjusted SET nav_adj = 150
        WHERE scheme_code IN ('real', 'excluded') AND nav_date >= '2026-05-04';
    CREATE TABLE intermediate.int_nav_breaks (scheme_code VARCHAR, nav_date DATE, action VARCHAR);
    INSERT INTO intermediate.int_nav_breaks VALUES
        ('real', '2026-05-04', 'real_reviewed'), ('excluded', '2026-05-04', 'exclude_reviewed');
    CREATE TABLE intermediate.int_fund_eligibility AS
        SELECT code AS scheme_code, code IN ('real', 'compared') AS is_metric_eligible
        FROM (VALUES ('real'), ('excluded'), ('new'), ('compared')) AS funds (code);
"""
NIFTY = "(SELECT fund_key FROM marts.dim_fund WHERE scheme_code = '^NSEI')"
FIRST = "(SELECT MIN(fund_key) FROM marts.fct_fund_metrics WHERE is_metric_eligible)"

# What is broken -> words in the name of each test that must catch it.
BROKEN = {
    "INSERT INTO marts.fct_nav_monthly SELECT * FROM marts.fct_nav_monthly LIMIT 1":
        ["unique_together_fct_nav_monthly"],
    "INSERT INTO marts.dim_fund SELECT * FROM marts.dim_fund LIMIT 1": ["unique_dim_fund_fund_key"],
    "UPDATE marts.fct_fund_year SET fund_key = -5 WHERE fund_key = (SELECT MIN(fund_key) "
    "FROM marts.fct_fund_year)": ["relationships_fct_fund_year"],
    "UPDATE marts.dim_fund SET plan_group = 'Unknown' WHERE scheme_code = '^NSEBANK'":
        ["accepted_values_dim_fund_plan_group"],
    "UPDATE marts.fct_transactions_demo SET is_synthetic = FALSE WHERE transaction_key = 1":
        ["accepted_values_fct_transactions_demo_is_synthetic"],
    f"UPDATE marts.fct_fund_metrics SET beta = 0.99 WHERE fund_key = {NIFTY}":
        ["assert_nifty_50_beta_is_one"],
    f"UPDATE marts.fct_fund_metrics SET volatility_1y = -0.1, return_1y = 14.89, "
    f"max_drawdown_1y = 0.2 WHERE fund_key = {FIRST}": [
        "in_range_fct_fund_metrics_volatility_1y", "in_range_fct_fund_metrics_return_1y",
        "in_range_fct_fund_metrics_max_drawdown_1y",
    ],
    "UPDATE marts.fct_plan_gap SET regular_fund_key = NULL WHERE fund_key = "
    "(SELECT MIN(fund_key) FROM marts.fct_plan_gap)": ["not_null_fct_plan_gap_regular_fund_key"],
    "UPDATE intermediate.int_nav_adjusted SET nav_adj = 70 "
    "WHERE scheme_code IN ('new', 'compared') AND nav_date >= '2026-05-04'":
        ["assert_no_unexplained_move_is_compared", "warn_unexplained_large_moves"],
}


def _results(project: Project) -> dict[str, tuple[str, int | None]]:
    """Run dbt's tests on the final tables and return each status and bad row count."""
    done = project.dbt_command(
        "test", "-s", "path:models/marts", "warn_unexplained_large_moves",
        "assert_no_unexplained_move_is_compared", "assert_mart_columns_are_described",
    )
    saved = json.loads((project.dbt / "target" / "run_results.json").read_text(encoding="utf-8"))
    results = {
        row["unique_id"].split(".")[2]: (row["status"], row["failures"])
        for row in saved["results"] if row["unique_id"].startswith("test.")
    }
    assert "error" not in {status for status, _ in results.values()}, done.stdout
    return results


def test_rules_pass_on_good_tables_and_catch_bad_ones(tmp_path: Path) -> None:
    """Good tables pass every test, and each broken rule fails its own test."""
    project = Project(tmp_path)
    with duckdb.connect(str(project.database)) as connection:
        connection.execute("CREATE SCHEMA marts")
        for file in sorted((ROOT / "data" / "marts").glob("*.parquet")):
            connection.execute(
                f"CREATE TABLE marts.{file.stem} AS SELECT * FROM '{file.as_posix()}'"
            )
        connection.execute(MOVES)
    good = _results(project)
    assert {name for name, (status, _) in good.items() if status != "pass"} == set()

    with duckdb.connect(str(project.database)) as connection:
        for statement in BROKEN:
            changed = connection.execute(statement).fetchall()[0][0]
            assert changed > 0, statement
    tables = project.dbt / "models" / "marts" / "_marts__models.yml"
    text = tables.read_text(encoding="utf-8")
    described = '        description: "Calendar year."\n'
    assert described in text
    tables.write_text(text.replace(described, "", 1), encoding="utf-8")

    bad = _results(project)
    for wanted in [*(name for names in BROKEN.values() for name in names),
                   "assert_mart_columns_are_described"]:
        caught = [status for name, (status, _) in bad.items() if name.startswith(wanted)]
        assert caught, f"no test is called {wanted}"
        expected = "warn" if wanted.startswith("warn") else "fail"
        assert expected in caught, wanted
    # Only the two funds without a decision are reported, and only one is compared.
    assert bad["warn_unexplained_large_moves"] == ("warn", 2)
    assert bad["assert_no_unexplained_move_is_compared"] == ("fail", 1)


def test_old_navs_fail_the_age_check(tmp_path: Path) -> None:
    """A weekend passes, a week warns and two weeks fail."""
    project = Project(tmp_path)
    statuses = {}
    for age in (3, 8, 14):
        with duckdb.connect() as connection:
            for name in ("amfi_nav_history", "amfi_nav_current", "yahoo_benchmark"):
                path = (project.data / "raw" / f"{name}_20240301.parquet").as_posix()
                connection.execute(
                    f"COPY (SELECT CURRENT_DATE::TIMESTAMP - INTERVAL {age} DAY AS date) "
                    f"TO '{path}'"
                )
        project.dbt_command("source", "freshness")
        saved = json.loads((project.dbt / "target" / "sources.json").read_text(encoding="utf-8"))
        statuses[age] = {row["status"] for row in saved["results"]}
        assert len(saved["results"]) == 3
    assert statuses == {3: {"pass"}, 8: {"warn"}, 14: {"error"}}
