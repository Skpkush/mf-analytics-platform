"""Run dbt on made-up funds and compare it with adjust_nav.py.

The real history has no bad prices, so only made-up funds can test those rules.
Skipped when dbt is not installed: python -m venv venv-dbt, then install
requirements-dbt.txt in it.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from scripts.analysis.check_dbt_parity import Comparison, compare
from scripts.transformation.adjust_nav import adjust

ROOT = Path(__file__).resolve().parents[1]
FUNDS = 100
DAYS = 60
FIRST_DAY = "2024-01-01"
SEED = 7
FUNDS_WITH_DECISIONS = 40  # Choosing decisions is the slow part of the test.
DECISION_COLUMNS = ["row_id", "decision"]
STEADY = "900001"  # Never has a large move.
SPLITTER = "900002"  # Gets a 10-for-1 split after the first load.
JUMPY = "900003"  # Two bad runs that touch, so the second jump is inside one long run.


def _dbt() -> str | None:
    """Find dbt in its own environment, or on the path."""
    for path in (ROOT / "venv-dbt/Scripts/dbt.exe", ROOT / "venv-dbt/bin/dbt"):
        if path.exists():
            return str(path)
    return shutil.which("dbt")


pytestmark = pytest.mark.skipif(_dbt() is None, reason="dbt is not installed")


def _awkward_navs(rng: np.random.Generator) -> np.ndarray:
    """Make one price path with splits, bad prices, zeros and near misses."""
    navs = 100 * np.cumprod(1 + rng.normal(0, 0.01, DAYS))
    for _ in range(rng.integers(0, 5)):
        day = int(rng.integers(1, DAYS))
        kind = rng.choice(["split", "bad", "small_bad", "zero", "fall"])
        length = int(rng.integers(1, 8))  # Both sides of the 5-day limit.
        if kind == "split":
            factor = rng.choice([0.5, 0.1, 0.01, 2, 5, 10]) * rng.uniform(0.94, 1.06)
            navs[day:] *= factor
        elif kind == "bad":
            navs[day : day + length] *= rng.choice([0.1, 0.4, 3, 10])
        elif kind == "small_bad":
            navs[day : day + length] *= rng.choice([0.7, 1.3])
        elif kind == "zero":
            navs[day : day + min(length, 2)] = 0
        else:
            navs[day:] *= rng.uniform(0.3, 0.85)
    return navs


def _rows(code: str, navs: np.ndarray, start: str = FIRST_DAY) -> pd.DataFrame:
    return pd.DataFrame({
        "scheme_code": code, "scheme_name": f"Fund {code}", "scheme_type": "Test AMC",
        "date": pd.date_range(start, periods=len(navs)), "nav": navs,
    })


def _python(history: pd.DataFrame, decisions: pd.Series) -> pd.DataFrame:
    named = history.rename(columns={"scheme_type": "amc"}).assign(category="Equity")
    return adjust(named, decisions)[0]


def _usable_decisions(history: pd.DataFrame, rng: np.random.Generator) -> pd.Series:
    """Pick random decisions, leaving out those that adjust_nav.py refuses."""
    chosen: dict[str, str] = {}
    for code, fund in list(history.groupby("scheme_code"))[:FUNDS_WITH_DECISIONS]:
        moved = fund[(fund["nav"].pct_change().abs() > 0.2) & (fund["nav"] > 0)]
        kept: dict[str, str] = {}
        for date in moved["date"]:
            if rng.random() < 0.3:
                continue
            choice = str(rng.choice(["split", "bad_tick", "bad_tick", "real", "exclude"]))
            trial = kept | {f"{code}_{date:%Y%m%d}": choice}
            try:
                _python(fund, pd.Series(trial, dtype=object))
            except ValueError:
                continue
            kept = trial
        chosen |= kept
    return pd.Series(chosen, dtype=object)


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

    def build(
        self, history: pd.DataFrame, decisions: pd.Series, command: str = "build"
    ) -> subprocess.CompletedProcess:
        """Add a newer raw file, as a daily download would, and run dbt.

        `run` is faster than `build`, because it skips dbt's own tests and the seeds.
        """
        self.loads += 1
        history.to_parquet(self.data / "raw" / f"amfi_nav_history_2024030{self.loads}.parquet")
        rows = pd.DataFrame({"row_id": decisions.index, "decision": decisions.to_numpy()})
        rows.to_csv(self.data / "reference" / "nav_break_decisions.csv", index=False)
        arguments = [_dbt(), command, "--profiles-dir", ".", "-s", "+int_nav_adjusted"]
        return subprocess.run(arguments, cwd=self.dbt, capture_output=True, text=True, timeout=120)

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


def test_dbt_matches_python_through_five_loads(tmp_path: Path) -> None:
    """First load, new day, new split, corrected history, then a decision that can't be used."""
    rng = np.random.default_rng(SEED)
    none = pd.Series(dtype=object)
    project = Project(tmp_path)
    awkward = [_rows(str(100_000 + n), _awkward_navs(rng)) for n in range(FUNDS)]
    calm = [_rows(code, np.linspace(100, 110, DAYS)) for code in (STEADY, SPLITTER)]
    jumpy = np.repeat([100.0, 1000.0, 100.0, 1000.0, 100.0], [20, 4, 5, 4, 27])
    calm.append(_rows(JUMPY, jumpy))
    history = pd.concat([*awkward, *calm], ignore_index=True)

    # 1. First load, with every rule used at least once.
    done = project.build(history, none)
    assert done.returncode == 0, done.stdout
    expected = _python(history, none)
    flags = set(expected["quality_flag"])
    assert flags == {"ok", "no_nav", "bad_tick_auto", "split_auto", "needs_review"}
    assert project.differences(expected) == 0

    # 2. A normal new day adds rows and leaves old ones alone.
    project.spoil(STEADY)
    project.spoil(SPLITTER)
    last = history.groupby("scheme_code").tail(1)
    next_day = last.assign(date=last["date"] + pd.Timedelta(days=1))
    history = pd.concat([history, next_day], ignore_index=True)
    done = project.build(history, none, "run")
    assert done.returncode == 0, done.stdout
    assert project.first_nav(STEADY) == -1
    assert project.first_nav(SPLITTER) == -1
    # Only the two spoiled rows differ, counted once from each side.
    assert project.differences(_python(history, none)) == 4

    # 3. A split rebuilds that fund from its first day, and no other fund.
    start = history["date"].max() + pd.Timedelta(days=1)
    split = _rows(SPLITTER, np.full(7, 11.0), start)
    history = pd.concat([history, split, _rows(STEADY, np.full(7, 110.0), start)])
    done = project.build(history, none, "run")
    assert done.returncode == 0, done.stdout
    assert project.first_nav(SPLITTER) == pytest.approx(10.0)
    assert project.first_nav(STEADY) == -1

    # 4. A corrected old NAV rebuilds its fund too, and a person's decisions are used.
    corrected = (history["scheme_code"] == STEADY) & (history["date"] == "2024-01-10")
    history.loc[corrected, "nav"] += 0.5
    decisions = _usable_decisions(history, rng)
    # The split decision is inside the bad run, so both sides ignore it.
    decisions[f"{JUMPY}_20240121"] = "bad_tick"
    decisions[f"{JUMPY}_20240125"] = "split"
    done = project.build(history, decisions)
    assert done.returncode == 0, done.stdout
    expected = _python(history, decisions)
    reviewed = {f"{name}_reviewed" for name in ("split", "bad_tick", "real", "exclude")}
    assert reviewed <= set(expected["quality_flag"])
    assert project.differences(expected) == 0

    # 5. A split decision on a quiet day stops the build.
    done = project.build(history, pd.Series({f"{STEADY}_20240115": "split"}))
    assert done.returncode != 0
    assert "assert_split_decisions_can_be_used" in done.stdout
