"""Rebuild every table, analysis and number in this project from the committed raw files.

It downloads no market data and needs no database. The first run also installs dbt in its
own environment, venv-dbt, because dbt needs an older protobuf than the app.

Files that git tracks are written again. With unchanged input and code, git can still show a
few changed tables, because dbt adds numbers in parallel and the last digits depend on the
order. `python -m scripts.analysis.check_dbt_parity` ignores differences that small.

Usage:
    python -m scripts.run_all
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
import venv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DBT_FOLDER = PROJECT_ROOT / "dbt"
DBT_ENVIRONMENT = PROJECT_ROOT / "venv-dbt"
DBT_PACKAGES = PROJECT_ROOT / "requirements-dbt.txt"
DBT_PROGRAMS = DBT_ENVIRONMENT / ("Scripts" if os.name == "nt" else "bin")
PROGRAM_SUFFIX = ".exe" if os.name == "nt" else ""
DBT = str(DBT_PROGRAMS / f"dbt{PROGRAM_SUFFIX}")

logger = logging.getLogger("run_all")


@dataclass(frozen=True)
class Step:
    """One command of the build."""

    name: str
    command: tuple[str, ...]
    folder: Path = PROJECT_ROOT


def _python(name: str, *arguments: str) -> Step:
    return Step(name, (sys.executable, *arguments))


def _dbt(name: str, *arguments: str) -> Step:
    return Step(name, (DBT, *arguments, "--profiles-dir", "."), DBT_FOLDER)


PUBLISH = ("run-operation", "publish", "--args", "{folder: ../data}")

# Each group waits for the one before it. Steps inside a group run at the same time.
GROUPS: tuple[tuple[Step, ...], ...] = (
    (_python("Clean the newest prices", "scripts/transformation/clean_nav.py"),),
    (_dbt("Build and test the tables", "build"),),
    (_dbt("Save the tables", *PUBLISH),),
    (_python("Write the app's daily prices", "scripts/etl/build_app_snapshot.py"),),
    (_python("Choose the five funds", "scripts/analytics/moderate_risk_shortlist.py"),),
    # The shortlist needs dbt's adjusted NAVs, and three of dbt's tables need the shortlist.
    (_dbt("Build again with the new shortlist", "build"),),
    (_dbt("Save the tables again", *PUBLISH),),
    (
        _python("Stress-test the shortlist", "-m", "scripts.analytics.shortlist_stress_test"),
        _python("Backtest the NAV trend", "scripts/ml/backtest_nav_trend.py"),
    ),
    (_python("Write the project's numbers", "scripts/analytics/build_metrics_manifest.py"),),
)


def install_dbt() -> None:
    """Make venv-dbt and install dbt in it, unless it is there already.

    Raises:
        subprocess.CalledProcessError: If the packages can't be installed.
    """
    if Path(DBT).exists():
        return
    logger.info("Installing dbt in %s", DBT_ENVIRONMENT.name)
    venv.create(DBT_ENVIRONMENT, with_pip=True)
    python = str(DBT_PROGRAMS / f"python{PROGRAM_SUFFIX}")
    subprocess.run([python, "-m", "pip", "install", "-q", "-r", str(DBT_PACKAGES)], check=True)


def run_step(step: Step) -> None:
    """Run one command and log how long it took.

    Raises:
        subprocess.CalledProcessError: If the command fails.
    """
    logger.info("Started: %s", step.name)
    start = time.monotonic()
    subprocess.run(
        step.command, cwd=step.folder, env=os.environ | {"PYTHONUTF8": "1"}, check=True
    )
    logger.info("Finished in %.0f seconds: %s", time.monotonic() - start, step.name)


def run_groups(groups: tuple[tuple[Step, ...], ...] = GROUPS) -> None:
    """Run every group in order. A failed step stops the groups after it.

    Raises:
        subprocess.CalledProcessError: If a command fails.
    """
    for group in groups:
        with ThreadPoolExecutor(max_workers=len(group)) as pool:
            list(pool.map(run_step, group))


def main() -> int:
    """Build everything. Returns 0 only when every step worked."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
    start = time.monotonic()
    try:
        install_dbt()
        run_groups()
    except subprocess.CalledProcessError as error:
        logger.error("Stopped. This command failed: %s", " ".join(map(str, error.cmd)))
        return 1
    logger.info("Everything is built, in %.0f minutes", (time.monotonic() - start) / 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
