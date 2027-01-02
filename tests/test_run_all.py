"""Check that the one build command runs its steps in order and stops when one fails."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from scripts import run_all
from scripts.run_all import GROUPS, PROJECT_ROOT, Step
from scripts.transformation import clean_nav

NAMES = [step.name for group in GROUPS for step in group]


def _write(path: Path, code: str = "") -> Step:
    """A step that leaves a file behind."""
    text = f"import pathlib, sys; pathlib.Path({str(path)!r}).touch(); {code}"
    return Step(path.name, (sys.executable, "-c", text))


def test_every_script_exists() -> None:
    """A renamed script must not break the command unnoticed."""
    for group in GROUPS:
        for step in group:
            if step.command[0] != sys.executable:
                continue
            target = step.command[-1]
            if step.command[1] == "-m":
                target = target.replace(".", "/") + ".py"
            assert (PROJECT_ROOT / target).is_file(), step.name


def test_the_shortlist_sits_between_two_builds() -> None:
    """It reads dbt's adjusted NAVs, and dbt's tables read the shortlist."""
    shortlist = NAMES.index("Choose the five funds")
    assert NAMES.index("Save the tables") < shortlist
    assert shortlist < NAMES.index("Build again with the new shortlist")
    assert NAMES[-1] == "Write the project's numbers"


def test_a_failed_step_stops_the_rest(tmp_path: Path) -> None:
    """Later steps must not run on half-built data."""
    groups = (
        (_write(tmp_path / "first"),),
        (_write(tmp_path / "second", "sys.exit(3)"), _write(tmp_path / "beside")),
        (_write(tmp_path / "third"),),
    )
    with pytest.raises(subprocess.CalledProcessError):
        run_all.run_groups(groups)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["beside", "first", "second"]


def test_a_failure_gives_an_error_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """Other programs, such as GitHub, must see that the build failed."""
    def fail() -> None:
        raise subprocess.CalledProcessError(1, ["dbt", "build"])

    monkeypatch.setattr(run_all, "install_dbt", lambda: None)
    monkeypatch.setattr(run_all, "run_groups", fail)
    assert run_all.main() == 1


def test_clean_files_are_named_after_the_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cleaning the same download on another day must not add a second file."""
    monkeypatch.setattr(clean_nav, "DATA_RAW", tmp_path)
    monkeypatch.setattr(clean_nav, "DATA_PROCESSED", tmp_path)
    table = pd.DataFrame({"nav": [1.0]})
    for day in ("20260529", "20261228"):
        table.to_parquet(tmp_path / f"amfi_nav_current_{day}.parquet")
    saved = clean_nav.save_processed(table, "nav_amfi_clean", "amfi_nav_current")
    assert saved.name == "nav_amfi_clean_20261228.parquet"
