"""Check that the Power BI project and its setup guide match the files in data/marts."""

from __future__ import annotations

import re
from pathlib import Path

import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GUIDE = PROJECT_ROOT / "docs" / "powerbi" / "new_report_setup.md"
MARTS = PROJECT_ROOT / "data" / "marts"
MODEL = PROJECT_ROOT / "powerbi" / "report" / "mf_analytics.SemanticModel" / "definition"


def test_guide_matches_the_marts() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    queries = dict(re.findall(r"### (\w+)\n\n```m\n(.*?)```", text, flags=re.DOTALL))
    files = {path.stem: pq.ParquetFile(path) for path in MARTS.glob("*.parquet")}
    assert set(queries) == set(files)
    for name, file in files.items():
        columns = re.findall(r'\{"(\w+)", ', queries[name])
        assert columns == file.schema_arrow.names
        assert f'DataFolder & "{name}.parquet"' in queries[name]
        meta = file.metadata
        assert f"| `{name}` | {meta.num_rows:,} | {meta.num_columns} |" in text


def test_model_has_every_mart_column() -> None:
    for path in MARTS.glob("*.parquet"):
        text = (MODEL / "tables" / f"{path.stem}.tmdl").read_text(encoding="utf-8")
        columns = re.findall(r"^\t\tsourceColumn: (\w+)\s*$", text, flags=re.MULTILINE)
        assert sorted(columns) == sorted(pq.ParquetFile(path).schema_arrow.names)
        assert f'DataFolder & "{path.name}"' in text


def test_synthetic_tables_say_so() -> None:
    for path in MARTS.glob("*_demo.parquet"):
        text = (MODEL / "tables" / f"{path.stem}.tmdl").read_text(encoding="utf-8")
        assert text.startswith("/// SYNTHETIC")


def test_relationships_are_one_way_and_match() -> None:
    text = (MODEL / "relationships.tmdl").read_text(encoding="utf-8")
    links = re.findall(r"fromColumn: (\w+)\.(\w+)\s+toColumn: (\w+)\.(\w+)", text)
    keys = {"dim_fund": "fund_key", "dim_date": "date_key", "dim_investor_demo": "investor_key"}
    expected = {
        (path.stem, key, dim, key)
        for path in MARTS.glob("fct_*.parquet")
        for dim, key in keys.items()
        # The walk-forward table is a results table, so it stays unconnected.
        if key in pq.ParquetFile(path).schema_arrow.names and path.stem != "fct_walk_forward"
    }
    assert len(links) == len(expected) == 9
    assert set(links) == expected
    assert "bothDirections" not in text
    assert "isActive: false" not in text
    assert "fromCardinality: one" not in text
