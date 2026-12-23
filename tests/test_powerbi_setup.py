"""Check that the Power BI setup guide matches the files in data/marts."""

from __future__ import annotations

import re
from pathlib import Path

import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GUIDE = PROJECT_ROOT / "docs" / "powerbi" / "new_report_setup.md"
MARTS = PROJECT_ROOT / "data" / "marts"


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
