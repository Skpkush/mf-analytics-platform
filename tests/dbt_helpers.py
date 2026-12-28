"""A small copy of the dbt project that tests can load with made-up data."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import duckdb
import pandas as pd

from scripts.analysis.check_dbt_parity import Comparison, compare

ROOT = Path(__file__).resolve().parents[1]
FIRST_DAY = "2024-01-01"


def find_dbt() -> str | None:
    """Find dbt in its own environment, or on the path."""
    for path in (ROOT / "venv-dbt/Scripts/dbt.exe", ROOT / "venv-dbt/bin/dbt"):
        if path.exists():
            return str(path)
    return shutil.which("dbt")


class Project:
    """A copy of the dbt project with its own small data folder."""

    def __init__(self, folder: Path) -> None:
        self.dbt = folder / "dbt"
        self.data = folder / "data"
        self.database = self.data / "dbt" / "mf_analytics.duckdb"
        self.loads = 0
        shutil.copytree(ROOT / "dbt", self.dbt, ignore=shutil.ignore_patterns("target", "logs"))
        for name in ("raw", "reference", "dbt"):
            (self.data / name).mkdir(parents=True)
        rates = ROOT / "data" / "reference" / "risk_free_rate.csv"
        shutil.copy(rates, self.data / "reference")
        self._save_decisions(pd.Series(dtype=object))

    def _save_decisions(self, decisions: pd.Series) -> None:
        rows = pd.DataFrame({"row_id": decisions.index, "decision": decisions.to_numpy()})
        rows.to_csv(self.data / "reference" / "nav_break_decisions.csv", index=False)

    def build(
        self,
        history: pd.DataFrame,
        decisions: pd.Series,
        command: str = "build",
        target: str = "int_nav_adjusted",
    ) -> subprocess.CompletedProcess:
        """Add a newer raw file, as a daily download would, and run dbt.

        `run` is faster than `build`, because it skips dbt's own tests and the seeds.
        """
        self.loads += 1
        history.to_parquet(self.data / "raw" / f"amfi_nav_history_2024030{self.loads}.parquet")
        self._save_decisions(decisions)
        arguments = ["-s", f"+{target}"]
        if command == "build":  # Skip tests that also need a table outside this selection.
            arguments += ["--indirect-selection", "cautious"]
        return self.dbt_command(command, *arguments)

    def dbt_command(self, *arguments: str) -> subprocess.CompletedProcess:
        """Run one dbt command in this copy."""
        return subprocess.run(
            [find_dbt(), *arguments, "--profiles-dir", "."],
            cwd=self.dbt, capture_output=True, text=True, timeout=120,
        )

    def differences(self, expected: pd.DataFrame) -> int:
        """Count the rows that differ from the Python result."""
        with duckdb.connect(str(self.database), read_only=True) as connection:
            connection.register("expected", expected)
            result = compare(connection, Comparison(
                "made-up funds",
                "SELECT scheme_code, date::DATE AS nav_date, nav_raw, "
                "CASE WHEN NOT ISNAN(nav_adj) THEN nav_adj END AS nav_adj, adjustment_factor, "
                "quality_flag FROM expected",
                "SELECT scheme_code, nav_date, nav_raw, nav_adj, adjustment_factor, quality_flag "
                "FROM intermediate.int_nav_adjusted",
                keys=("scheme_code", "nav_date"),
                close=("nav_adj", "adjustment_factor"),
            ))
        assert result.expected_rows > 0
        return result.only_expected + result.only_actual

    def spoil(self, code: str) -> None:
        """Change a fund's first stored row, to see later whether it was written again."""
        with duckdb.connect(str(self.database)) as connection:
            connection.execute(
                "UPDATE intermediate.int_nav_adjusted SET nav_adj = -1 "
                "WHERE scheme_code = ? AND nav_date = ?", [code, FIRST_DAY]
            )

    def first_nav(self, code: str) -> float:
        """Read a fund's first adjusted NAV."""
        with duckdb.connect(str(self.database), read_only=True) as connection:
            return connection.execute(
                "SELECT nav_adj FROM intermediate.int_nav_adjusted "
                "WHERE scheme_code = ? AND nav_date = ?", [code, FIRST_DAY]
            ).fetchone()[0]
