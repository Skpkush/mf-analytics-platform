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
    assert len(links) == len(expected) == 12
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


def _fields(node: object, aliases: dict[str, str] | None = None) -> set[tuple[str, str]]:
    """Collect every (table, column or measure) used anywhere in a visual.

    Filters name a table once, in "From", then refer to it by a short alias.
    """
    aliases = dict(aliases or {})
    found: set[tuple[str, str]] = set()
    if isinstance(node, dict):
        aliases |= {table["Name"]: table["Entity"] for table in node.get("From", [])}
        for kind in ("Column", "Measure"):
            field = node.get(kind)
            if isinstance(field, dict) and "Property" in field:
                source = field["Expression"]["SourceRef"]
                table = source["Entity"] if "Entity" in source else aliases[source["Source"]]
                found.add((table, field["Property"]))
        for value in node.values():
            found |= _fields(value, aliases)
    elif isinstance(node, list):
        for value in node:
            found |= _fields(value, aliases)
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
        container = json.loads(path.read_text(encoding="utf-8"))
        assert _fields(container) <= known
        visual = container["visual"]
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


def test_market_page_claims_still_hold() -> None:
    """Fixed text on the page must stay true for both Direct and Regular plans."""
    funds = pd.read_parquet(MARTS / "fct_fund_metrics.parquet").merge(
        pd.read_parquet(MARTS / "dim_fund.parquet"), on="fund_key", validate="one_to_one"
    )
    index = funds[funds["is_benchmark"]].set_index("scheme_code")
    nifty, nifty_500 = index.loc["^NSEI"], index.loc["^CRSLDX"]
    assert nifty["cagr_1y"] < 0
    usable = funds[funds["is_metric_eligible"] & ~funds["is_benchmark"]]

    def beat(table: pd.DataFrame, column: str, benchmark: pd.Series) -> float:
        return (table[column].dropna() > benchmark[column]).mean()

    for plan in ("Direct", "Regular"):
        chosen = usable[usable["plan_group"] == plan]
        equity = chosen[chosen["asset_group"] == "Equity"]
        debt = chosen[chosen["asset_group"] == "Debt"]
        assert all(beat(equity, f"cagr_{years}y", nifty) > 0.8 for years in (1, 3, 5))
        assert beat(debt, "cagr_1y", nifty) > 0.9
        assert max(beat(debt, "cagr_3y", nifty), beat(debt, "cagr_5y", nifty)) < 0.1
        assert equity["cagr_5y"].median() > nifty["cagr_5y"] + 0.03
        assert debt["cagr_5y"].median() < nifty["cagr_5y"]
        assert beat(chosen, "cagr_5y", nifty_500) < beat(chosen, "cagr_5y", nifty)
        assert equity["volatility_1y"].median() > 10 * debt["volatility_1y"].median()


def test_sector_and_summary_claims_still_hold() -> None:
    """Fixed text on both pages must stay true for Direct and Regular plans."""
    labels = pd.read_parquet(MARTS / "dim_fund.parquet")
    funds = pd.read_parquet(MARTS / "fct_fund_metrics.parquet").merge(labels, on="fund_key")
    years = pd.read_parquet(MARTS / "fct_fund_year.parquet").merge(labels, on="fund_key")
    nifty = funds[funds["scheme_code"] == "^NSEI"].iloc[0]
    nifty_years = years[years["scheme_code"] == "^NSEI"].set_index("year_label")["year_return"]
    usable = funds[funds["is_metric_eligible"] & ~funds["is_benchmark"]]

    for plans in (["Direct", "ETF"], ["Regular"]):
        chosen = usable[usable["plan_group"].isin(plans)]
        sectors = chosen[chosen["sector"].notna() & (chosen["sector"] != "Broad theme")]
        middle = sectors.groupby("sector")[["cagr_3y", "max_drawdown_3y"]].median()
        assert middle["cagr_3y"].idxmin() == "Technology"
        assert middle.loc["Technology", "cagr_3y"] < nifty["cagr_3y"]
        assert middle.loc["Healthcare", "cagr_3y"] > nifty["cagr_3y"] + 0.1
        extra_fall = nifty["max_drawdown_3y"] - middle.loc["Healthcare", "max_drawdown_3y"]
        assert abs(extra_fall) < 0.01
        by_year = years[years["plan_group"].isin(plans)]
        table = by_year[by_year["sector"].isin(middle.index)].pivot_table(
            index="sector", columns="year_label", values="year_return", aggfunc="median"
        )
        assert table.idxmax().nunique() > 1
        assert table.loc["Healthcare", "2022"] < 0
        assert table["2024"].rank(ascending=False)["Healthcare"] <= 2
        equity = by_year[by_year["asset_group"] == "Equity"].groupby("year_label")["year_return"]
        lagged = equity.median() < nifty_years
        assert set(lagged[lagged].index) == {"2022", "2025"}

    gaps = pd.read_parquet(MARTS / "fct_plan_gap.parquet").merge(labels, on="fund_key")
    assert gaps.groupby("asset_group")["gap_3y"].median().idxmax() == "Equity"


def test_reset_buttons_restore_the_starting_filter() -> None:
    """Every page with filters needs a reset that covers each filter and its starting choice."""
    saved = {}
    for path in (REPORT / "definition" / "bookmarks").glob("*.bookmark.json"):
        state = json.loads(path.read_text(encoding="utf-8"))["explorationState"]
        section = state["sections"][state["activeSection"]]
        saved[state["activeSection"]] = section["visualContainers"]

    slicers: dict[str, dict[str, dict]] = {}
    for path in (REPORT / "definition" / "pages").glob("*/visuals/*/visual.json"):
        visual = json.loads(path.read_text(encoding="utf-8"))
        if visual["visual"]["visualType"] == "slicer":
            slicers.setdefault(path.parts[-4], {})[visual["name"]] = visual

    assert saved.keys() == slicers.keys()
    for page, on_page in slicers.items():
        assert saved[page].keys() == on_page.keys()
        for name, slicer in on_page.items():
            objects = saved[page][name]["singleVisual"]["objects"]
            assert objects.get("merge", {}).get("general") == [
                {"properties": {"filter": general["properties"]["filter"]}}
                for general in slicer["visual"]["objects"].get("general", [])
            ] or (not objects and "general" not in slicer["visual"]["objects"])
            if "filterConfig" in slicer:
                kept = slicer["filterConfig"]["filters"][0]["filter"]
                assert saved[page][name]["filters"]["byExpr"][0]["filter"] == kept


def test_fund_risk_and_cost_claims_still_hold() -> None:
    """Fixed text on these pages must stay true for Direct and Regular plans."""
    labels = pd.read_parquet(MARTS / "dim_fund.parquet")
    funds = pd.read_parquet(MARTS / "fct_fund_metrics.parquet").merge(labels, on="fund_key")
    months = pd.read_parquet(MARTS / "fct_market_months.parquet").merge(labels, on="fund_key")
    nifty = funds[funds["scheme_code"] == "^NSEI"].iloc[0]
    usable = funds[funds["is_metric_eligible"] & ~funds["is_benchmark"]]

    for plans in (["Direct", "ETF"], ["Regular"]):
        chosen = usable[usable["plan_group"].isin(plans)]
        fall = chosen.groupby("asset_group")["max_drawdown_3y"].median()
        assert fall["Equity"] < nifty["max_drawdown_3y"] - 0.02
        assert 0.4 < fall["Hybrid"] / nifty["max_drawdown_3y"] < 0.6
        assert fall["Debt"] > -0.01

        equity = chosen[chosen["asset_group"] == "Equity"].groupby("sub_category")
        middle = equity[["cagr_3y", "max_drawdown_3y"]].median()
        assert middle["cagr_3y"].idxmax() == "Mid Cap Fund"
        assert middle.loc["Mid Cap Fund", "max_drawdown_3y"] < nifty["max_drawdown_3y"]
        small_and_mid = {"Small Cap Fund", "Mid Cap Fund"}
        assert set(middle["max_drawdown_3y"].nsmallest(2).index) == small_and_mid
        assert set(middle["cagr_3y"].nlargest(3).index) >= small_and_mid

        by_group = months[months["plan_group"].isin(plans)].groupby("asset_group")
        month = by_group[["return_rising", "return_falling"]].median()
        kept = month.loc["Hybrid"] / month.loc["Equity"]
        assert kept["return_rising"] > 0.5
        assert 0 < kept["return_falling"] < 0.4

    gaps = pd.read_parquet(MARTS / "fct_plan_gap.parquet").merge(labels, on="fund_key")
    assert (gaps.loc[gaps["asset_group"] == "Equity", "gap_3y"].dropna() > 0).all()


def test_labels_have_no_garbled_text() -> None:
    funds = pd.read_parquet(MARTS / "dim_fund.parquet")
    for column in ("sub_category", "asset_group", "amc_short_name", "fund_label"):
        assert funds[column].dropna().map(str.isascii).all()


def test_fund_labels_tell_plans_apart() -> None:
    funds = pd.read_parquet(MARTS / "dim_fund.parquet")
    regular = funds["plan_group"] == "Regular"
    assert (funds["fund_label"].str.endswith("(Regular)") == regular).all()


def test_sector_review_list_matches_the_data() -> None:
    listed = pd.read_csv(GUIDE.parent / "sector_labels.csv", dtype=str)
    funds = pd.read_parquet(MARTS / "dim_fund.parquet").merge(
        pd.read_parquet(MARTS / "fct_fund_metrics.parquet"), on="fund_key"
    )
    funds = funds[
        funds["is_metric_eligible"] & (funds["plan_group"] != "Regular") & funds["sector"].notna()
    ]
    expected = dict(zip(funds["scheme_code"], funds["sector"], strict=True))
    assert dict(zip(listed["scheme_code"], listed["sector"], strict=True)) == expected


def test_every_page_has_the_menu_and_size() -> None:
    for path in (REPORT / "definition" / "pages").glob("*/page.json"):
        page = json.loads(path.read_text(encoding="utf-8"))
        if page.get("type") == "Tooltip":
            # The hover card is a small hidden page, so it has no menu.
            assert page["visibility"] == "HiddenInViewMode"
            continue
        assert (page["width"], page["height"]) == (1440, 810)
        kinds = [
            json.loads(visual.read_text(encoding="utf-8"))["visual"]["visualType"]
            for visual in path.parent.glob("visuals/*/visual.json")
        ]
        assert kinds.count("pageNavigator") == 1


def _pages() -> dict[str, tuple[dict, dict[str, dict]]]:
    """Read every report page as {display name: (page, {visual name: visual})}."""
    pages = {}
    for path in (REPORT / "definition" / "pages").glob("*/page.json"):
        page = json.loads(path.read_text(encoding="utf-8"))
        visuals = [
            json.loads(item.read_text(encoding="utf-8"))
            for item in path.parent.glob("visuals/*/visual.json")
        ]
        pages[page["displayName"]] = (page, {visual["name"]: visual for visual in visuals})
    return pages


def test_report_has_the_nine_planned_pages_in_order() -> None:
    meta = REPORT / "definition" / "pages" / "pages.json"
    order = json.loads(meta.read_text(encoding="utf-8"))["pageOrder"]
    names = {page["name"]: title for title, (page, _) in _pages().items()}
    assert [names[key] for key in order] == [
        "Summary",
        "Market Overview",
        "Sector Analysis",
        "Fund Finder",
        "Risk",
        "Cost",
        "Advisor Shortlist",
        "Fund Detail",
        "Investor Demo",
        "Hover details",
    ]


def test_fund_detail_opens_from_a_fund_name() -> None:
    page, _ = _pages()["Fund Detail"]
    assert page["pageBinding"]["type"] == "Drillthrough"
    (parameter,) = page["pageBinding"]["parameters"]
    (page_filter,) = page["filterConfig"]["filters"]
    assert parameter["boundFilter"] == page_filter["name"]
    assert parameter["fieldExpr"] == page_filter["field"]
    assert page_filter["field"]["Column"]["Property"] == "fund_label"
    # Drill through needs the same field on the page the reader starts from.
    for name in ("Fund Finder", "Sector Analysis", "Cost", "Advisor Shortlist"):
        assert '"dim_fund.fund_label"' in json.dumps(_pages()[name][1])
    default = page_filter["filter"]["Where"][0]["Condition"]["In"]["Values"][0][0]
    labels = pd.read_parquet(MARTS / "dim_fund.parquet")["fund_label"]
    assert default["Literal"]["Value"].strip("'") in set(labels)


def test_hover_cards_point_to_the_hover_page() -> None:
    pages = _pages()
    target = pages["Hover details"][0]["name"]
    linked = 0
    for _, visuals in pages.values():
        for visual in visuals.values():
            boxes = visual["visual"].get("visualContainerObjects", {})
            for tooltip in boxes.get("visualTooltip", []):
                assert tooltip["properties"]["section"]["expr"]["Literal"]["Value"] == f"'{target}'"
                linked += 1
    assert linked == 10


def test_demo_figures_are_labelled_synthetic() -> None:
    pages = _pages()
    _, demo = pages["Investor Demo"]
    assert "SYNTHETIC DATA" in json.dumps(demo)
    for title, (_, visuals) in pages.items():
        for visual in visuals.values():
            if "(Demo)" not in json.dumps(visual) and "_demo" not in json.dumps(visual):
                continue
            assert title == "Investor Demo"
            shown = visual["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"]
            assert "(synthetic)" in shown["expr"]["Literal"]["Value"]


def test_phone_layout_fits_and_does_not_overlap() -> None:
    page, visuals = _pages()["Summary"]
    folder = REPORT / "definition" / "pages" / page["name"] / "visuals"
    boxes = {
        path.parent.name: json.loads(path.read_text(encoding="utf-8"))["position"]
        for path in folder.glob("*/mobile.json")
    }
    left_out = {visuals[name]["visual"]["visualType"] for name in visuals.keys() - boxes.keys()}
    assert left_out <= {"textbox", "pageNavigator"}
    # The Open buttons sit on top of their text cards on purpose.
    cards = [
        box for name, box in boxes.items()
        if visuals[name]["visual"]["visualType"] != "actionButton"
    ]
    for box in boxes.values():
        assert box["x"] >= 0 and box["x"] + box["width"] <= 320
    for i, one in enumerate(cards):
        for two in cards[i + 1 :]:
            assert (
                one["x"] + one["width"] <= two["x"]
                or two["x"] + two["width"] <= one["x"]
                or one["y"] + one["height"] <= two["y"]
                or two["y"] + two["height"] <= one["y"]
            )


def test_ranks_skip_funds_without_a_sharpe() -> None:
    """In DAX a blank counts as 0, so it would beat every negative Sharpe."""
    model = (MODEL / "tables" / "_Measures.tmdl").read_text(encoding="utf-8")
    ranks = re.findall(r"FILTER \( Rivals, (.+?) \) \) \+ 1", model)
    assert ranks == ["NOT ISBLANK ( [@Sharpe] ) && [@Sharpe] > ThisFund"] * 2


def test_hdfc_role_keeps_the_indices() -> None:
    """Without the benchmark condition, every Nifty 50 comparison goes blank for the role."""
    role = (MODEL / "roles" / "AMC_HDFC.tmdl").read_text(encoding="utf-8")
    rule = '[amc_short_name] = "HDFC" || [is_benchmark] = TRUE ()'
    assert "modelPermission: read\n" in role
    assert re.findall(r"tablePermission (\w+) = (.+)", role) == [("dim_fund", rule)]
    assert "ref role AMC_HDFC" in (MODEL / "model.tmdl").read_text(encoding="utf-8")
    assert rule in (GUIDE.parent / "row_level_security.md").read_text(encoding="utf-8")


def test_security_guide_matches_the_data() -> None:
    funds = pd.read_parquet(MARTS / "dim_fund.parquet")
    metrics = pd.read_parquet(MARTS / "fct_fund_metrics.parquet").merge(funds, on="fund_key")
    usable = metrics[metrics["is_metric_eligible"] & ~metrics["is_benchmark"]]
    hdfc = funds[funds["amc_short_name"] == "HDFC"]
    shortlist = pd.read_parquet(MARTS / "fct_shortlist.parquet")
    holdings = pd.read_parquet(MARTS / "fct_holdings_demo.parquet")

    def seen(table: pd.DataFrame) -> pd.DataFrame:
        return table[table["fund_key"].isin(hdfc["fund_key"])]

    indices = int(funds["is_benchmark"].sum())
    investors = holdings["investor_key"].nunique()
    text = (GUIDE.parent / "row_level_security.md").read_text(encoding="utf-8")
    for row in (
        f"usable figures | {len(usable):,} | {len(seen(usable))} |",
        f"Indices | {indices} | {indices} |",
        f"Shortlist table | {len(shortlist)} | {len(seen(shortlist))} |",
        f"(synthetic) | {investors} | {seen(holdings)['investor_key'].nunique()} |",
    ):
        assert row in text
    assert seen(usable).loc[lambda t: t["sector"] == "Healthcare", "cagr_3y"].isna().all()


def test_category_comparisons_need_more_than_one_house() -> None:
    model = (MODEL / "tables" / "_Measures.tmdl").read_text(encoding="utf-8")
    for name in (
        "Sharpe Rank in Category",
        "Category Median Year Return",
        "Category Text 3Y Return",
        "Category Text Worst Fall",
        "Category Text Volatility",
    ):
        body = model.split(f"measure '{name}' =")[1].split("displayFolder")[0]
        assert "[Fund Houses Visible] > 1" in body


def test_theme_copies_match() -> None:
    name = "theme_mf_analytics.json"
    copy = REPORT / "StaticResources" / "RegisteredResources" / name
    assert json.loads(copy.read_text(encoding="utf-8")) == json.loads(
        (PROJECT_ROOT / "powerbi" / name).read_text(encoding="utf-8")
    )
