"""Check the tool that runs the SQL practice files."""

from __future__ import annotations

import pytest

from scripts.analysis.run_query import MARTS_DIR, run_query


def test_every_mart_can_be_queried_by_name() -> None:
    for path in MARTS_DIR.glob("*.parquet"):
        assert run_query(f"SELECT COUNT(*) AS n FROM {path.stem}")["n"].item() > 0


def test_a_file_with_only_comments_says_so() -> None:
    with pytest.raises(ValueError, match="no query"):
        run_query("-- only a question\n")
