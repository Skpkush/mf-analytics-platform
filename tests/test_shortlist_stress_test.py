"""Check the harder tests of the shortlist, and the text written about them."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from scripts.analytics import moderate_risk_shortlist as screen
from scripts.analytics import shortlist_stress_test as stress

ROOT = screen.PROJECT_ROOT
RESULTS = json.loads(stress.RESULTS_FILE.read_text(encoding="utf-8"))


def _text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8").replace("−", "-").replace("*", "")


def test_worst_falls_by_hand() -> None:
    paths = np.array([[1.0, 1.0], [1.2, 1.1], [0.9, 1.2], [1.3, 1.3]])
    assert stress.worst_falls(paths) == pytest.approx([-0.25, 0.0])


def test_basket_is_bought_once_and_held() -> None:
    paths = np.array([[1.0, 1.0, 1.0], [2.0, 1.0, 5.0]])
    assert stress.basket_paths(paths, np.array([[0, 1]]))[:, 0].tolist() == [1.0, 1.5]


def test_fair_baskets_keep_the_category_mix_without_repeats() -> None:
    categories = np.array(["A"] * 4 + ["B"] * 5 + ["C"] * 3)
    baskets = stress.fair_baskets(["B", "A", "B"], categories, np.random.default_rng(1), 200)
    assert baskets.shape == (200, 3)
    for basket in baskets:
        assert sorted(categories[basket]) == ["A", "B", "B"]
        assert len(set(basket)) == 3
    assert set(baskets.ravel()) == set(range(9))


def test_gold_share_finds_a_known_mix() -> None:
    rng = np.random.default_rng(2)
    dates = pd.bdate_range("2022-01-03", periods=600)
    moves = pd.DataFrame(rng.normal(0, 0.01, (600, 2)), index=dates, columns=["gold", "nifty"])
    levels = (1 + moves).cumprod()
    mixed = (1 + 0.2 * moves["gold"] + 0.5 * moves["nifty"]).cumprod()
    panel = pd.DataFrame({"mixed": mixed, "none": levels["nifty"]})
    share = stress.gold_share(panel, levels["gold"], levels["nifty"])
    assert share["mixed"] == pytest.approx(0.2, abs=0.01)
    assert share["none"] == pytest.approx(0, abs=0.001)


def test_resampled_days_come_in_blocks() -> None:
    days = stress.resample_days(252, np.random.default_rng(3))
    assert len(days) == 252
    assert days.min() >= 0
    assert days.max() < 252
    first = days[: stress.BLOCK_DAYS]
    assert ((np.diff(first) == 1) | (np.diff(first) == -251)).all()


@pytest.mark.skipif(not screen.ADJUSTED_NAV_FILE.exists(), reason="needs the built NAV file")
def test_it_repeats_the_first_walk_forward_test() -> None:
    panel, bench, meta, gold = stress.load_inputs("direct")
    old = pd.read_csv(screen.OUTPUT_DIR / "walk_forward.csv").iloc[5]
    pos = panel.index.get_loc(pd.Timestamp(old["formation"]))
    new = stress.run_start(pos, panel, bench, meta, gold)
    assert new is not None
    assert new["picks"] == old["picks"]
    for ours, theirs in (
        ("shortlist_return", "shortlist_return"),
        ("shortlist_fall", "shortlist_drawdown"),
        ("single_peer_fall", "peer_drawdown"),
    ):
        assert new[ours] == pytest.approx(old[theirs], abs=1e-6)


def test_saved_summary_matches_the_saved_dates() -> None:
    rows = pd.read_csv(stress.WINDOWS_FILE)
    for name, group in rows.groupby("test"):
        gap = (group["shortlist_fall"] - group["fair_fall"]).mean() * 100
        assert RESULTS[name]["gap_to_fair_pts"] == pytest.approx(gap, abs=0.006)
        assert RESULTS[name]["starts"] == len(group)


def test_page_shows_the_results() -> None:
    text = _text("docs/analysis/moderate_risk/stress_test.md")
    for name, result in RESULTS.items():
        if "starts" in result:
            row = (
                f"| {result['shortlist_fall_pct']:.2f}% | {result['fair_fall_pct']:.2f}% "
                f"| {result['gap_to_fair_pts']:.2f} "
                f"| {result['smaller_fall_than_fair_pct']:.1f}% of dates |"
            )
            assert row in text, name
    base, regular = RESULTS["all_funds"], RESULTS["regular_plans"]
    fall, earned = RESULTS["resampled_year_fall_gap"], RESULTS["resampled_year_return_gap"]
    for phrase in (
        f"There are {base['starts']} weekly start dates",
        f"not {base['starts']} separate tests",
        f"that gap is {base['gap_to_single_peers_pts']:.2f} points",
        f"fell {-base['valid_fall_pct']:.2f}%, only {base['gap_to_valid_pts']:.2f} points more",
        f"fell less in {fall['above_zero_pct']}% of those years",
        f"usual gap was {fall['middle_pts']:.2f} points",
        f"between {fall['low_pts']:.2f} and {fall['high_pts']:.2f}",
        f"ahead in only {earned['above_zero_pct']}% of years",
        f"returned {regular['shortlist_return_pct']:.2f}% a year",
        f"against {base['shortlist_return_pct']:.2f}% for Direct plans",
        f"grew {RESULTS['dividends']['index_fund_3y_pct']:.2f}% a year",
        f"against {RESULTS['dividends']['nifty_price_3y_pct']:.2f}% for the index",
    ):
        assert phrase in text
    assert RESULTS["dividends"]["same_funds_of_5"] == 5


def test_readme_and_app_wording_still_holds() -> None:
    base, no_gold = RESULTS["all_funds"], RESULTS["without_gold_10"]
    text = _text("README.md")
    assert f"worst fall was {base['gap_to_fair_pts']:.2f} points" in text
    assert f"it was {no_gold['gap_to_fair_pts']:.2f} points" in text
    # The app and README say most of the benefit came from gold, and that it earned a little less.
    assert 0 < no_gold["gap_to_fair_pts"] < base["gap_to_fair_pts"] / 4
    test = json.loads((screen.OUTPUT_DIR / "summary.json").read_text(encoding="utf-8"))
    walk = test["walk_forward"]
    less = walk["peer_return_pct"] - walk["shortlist_return_pct"]
    assert 0.2 < less < 1
    assert f"{less:.2f} percentage points a year less" in text
    assert f"in all {walk['windows']} overlapping" in text
    assert walk["shallower_than_peers_pct"] == 100
