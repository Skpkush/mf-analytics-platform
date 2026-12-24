"""Check that the Power BI project and its setup guide match the files in data/marts."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORT = PROJECT_ROOT / "powerbi" / "report" / "mf_analytics.Report"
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


def test_measures_match_their_document() -> None:
    model = (MODEL / "tables" / "_Measures.tmdl").read_text(encoding="utf-8")
    guide = (GUIDE.parent / "new_measures.md").read_text(encoding="utf-8")
    pattern = r"\tmeasure '([^']+)' =\n(.*?)\t\t(?:formatString|displayFolder)"
    in_model = {
        name: " ".join(body.split())
        for name, body in re.findall(pattern, model, flags=re.DOTALL)
    }
    in_guide = {
        name: " ".join(body.split())
        for name, body in re.findall(r"```dax\n(.+?) =\n(.*?)\n```", guide, flags=re.DOTALL)
    }
    assert len(in_model) == model.count("\tmeasure ")
    assert in_model == in_guide


def test_demo_measures_say_so() -> None:
    model = (MODEL / "tables" / "_Measures.tmdl").read_text(encoding="utf-8")
    for name, body in re.findall(
        r"\tmeasure '([^']+)' =\n(.*?)\t\t(?:formatString|displayFolder)", model, flags=re.DOTALL
    ):
        assert ("_demo" in body or "SIP Inflow" in body) == name.endswith("(Demo)")


def _fields(node: object) -> set[tuple[str, str]]:
    """Collect every (table, column or measure) used anywhere in a visual."""
    found: set[tuple[str, str]] = set()
    if isinstance(node, dict):
        for kind in ("Column", "Measure"):
            field = node.get(kind)
            if isinstance(field, dict) and "Property" in field:
                found.add((field["Expression"]["SourceRef"]["Entity"], field["Property"]))
        for value in node.values():
            found |= _fields(value)
    elif isinstance(node, list):
        for value in node:
            found |= _fields(value)
    return found


def test_visuals_use_fields_that_exist_and_have_alt_text() -> None:
    known = set()
    for path in (MODEL / "tables").glob("*.tmdl"):
        text = path.read_text(encoding="utf-8")
        for quoted, plain in re.findall(
            r"^\t(?:column|measure) (?:'([^']+)'|(\w+))", text, flags=re.MULTILINE
        ):
            known.add((path.stem, quoted or plain))
    visuals = list((REPORT / "definition" / "pages").glob("*/visuals/*/visual.json"))
    assert visuals
    for path in visuals:
        visual = json.loads(path.read_text(encoding="utf-8"))["visual"]
        assert _fields(visual) <= known
        assert visual["visualContainerObjects"]["general"][0]["properties"]["altText"]


def test_shortlist_page_claims_still_hold() -> None:
    """The page's titles are fixed text, so check them against the data."""
    test = pd.read_parquet(MARTS / "fct_walk_forward.parquet").groupby("approach")
    fall, earned = test["max_drawdown"].mean(), test["return_1y"].mean()
    ours, peers, random = "This shortlist", "Similar funds", "Random valid baskets"
    assert fall[ours] > fall[peers]
    assert abs(earned[ours] - earned[peers]) < 0.005
    assert abs(fall[ours] - fall[random]) < 0.005
    steps = pd.read_parquet(MARTS / "fct_shortlist_steps.parquet").set_index("step")["funds_left"]
    lost = -steps.diff()
    assert lost.idxmax() == "Passed the risk limits"
    funds = pd.read_parquet(MARTS / "fct_shortlist.parquet")
    assert (funds["category"] == "Multi Asset").sum() == 2


def test_theme_copies_match() -> None:
    name = "theme_mf_analytics.json"
    copy = REPORT / "StaticResources" / "RegisteredResources" / name
    assert json.loads(copy.read_text(encoding="utf-8")) == json.loads(
        (PROJECT_ROOT / "powerbi" / name).read_text(encoding="utf-8")
    )
