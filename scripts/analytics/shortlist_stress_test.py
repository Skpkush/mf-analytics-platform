"""Try to break the claim that the moderate-risk shortlist falls less than similar funds.

The first walk-forward test compared a basket of five funds with single peers. A basket
falls less than a single fund just by being spread out, so this script adds fair baskets:
random sets of five funds with the same category mix and no risk limits or score.

Tests:
    1. Weekly start dates instead of month-ends.
    2. The same test without funds that behave as if they hold a lot of gold.
    3. A block bootstrap of daily returns, to show how much one year can vary.
    4. The same test on Regular plans. NAVs already include costs, so none are subtracted.
    5. Today's screen with a Nifty 50 index fund, which includes dividends, as the benchmark.

The rules below were set before any result was seen, except the two gold limits noted there.

Usage:
    python -m scripts.analytics.shortlist_stress_test
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import numpy as np
import pandas as pd

from scripts.analytics import moderate_risk_shortlist as screen
from scripts.analytics.fund_metrics import load_benchmark

RESULTS_FILE = screen.OUTPUT_DIR / "stress_test.json"
WINDOWS_FILE = screen.OUTPUT_DIR / "stress_test_windows.csv"

GOLD_ETF = "113049"  # HDFC Gold ETF. A NAV, so it is priced at the same time as the funds.
INDEX_FUND = "120716"  # UTI Nifty 50 Index Fund, Direct Growth. It keeps dividends.
# 0.15 and 0.10 were set first. 0.15 removed almost no funds, so 0.12 and 0.08 were added
# after seeing that, to show how the result moves. All four are reported.
GOLD_LIMITS = (0.15, 0.12, 0.10, 0.08)
NO_GOLD_LIMIT = float("inf")  # Control: drops funds too new to measure, and nothing else.
WEEK = 5
N_BASKETS = 300
N_BOOTSTRAP = 100  # Resampled years for each start date.
BLOCK_DAYS = 20
RANGE_SHOWN = (5, 95)
WORKERS = 6

logger = logging.getLogger(__name__)


def worst_falls(paths: np.ndarray) -> np.ndarray:
    """Return the largest fall from a peak for each column of values.

    Args:
        paths: Values with days in rows and funds or baskets in columns.

    Returns:
        One value of zero or below per column.
    """
    return (paths / np.maximum.accumulate(paths, axis=0) - 1).min(axis=0)


def basket_paths(paths: np.ndarray, baskets: np.ndarray) -> np.ndarray:
    """Return the value of equal-weight, buy-and-hold baskets.

    Args:
        paths: Fund values that start at 1, with funds in columns.
        baskets: Column positions, one basket per row.

    Returns:
        Basket values, one basket per column.
    """
    return paths[:, baskets].mean(axis=2)


def fair_baskets(
    picked: list[str], categories: np.ndarray, rng: np.random.Generator, count: int = N_BASKETS
) -> np.ndarray:
    """Draw random baskets with the shortlist's category mix and no repeated fund.

    Args:
        picked: Category of each shortlisted fund.
        categories: Category of each available fund, by position.
        rng: Random generator.
        count: Number of baskets.

    Returns:
        Fund positions of shape (count, number of picks).
    """
    parts = []
    for category in sorted(set(picked)):
        pool = np.flatnonzero(categories == category)
        size = picked.count(category)
        order = rng.random((count, len(pool))).argsort(axis=1)[:, :size]
        parts.append(pool[order])
    return np.hstack(parts)


def gold_share(panel: pd.DataFrame, gold: pd.Series, bench: pd.Series) -> pd.Series:
    """Estimate how much of each fund behaves like gold, from weekly returns.

    Args:
        panel: Fund values over the lookback window.
        gold: Gold ETF values on the same dates.
        bench: Nifty 50 levels on the same dates.

    Returns:
        The gold slope of a regression on gold and the Nifty 50, per fund.
    """
    weekly = panel.iloc[::-WEEK].iloc[::-1].pct_change(fill_method=None).iloc[1:]
    drivers = pd.DataFrame({"gold": gold, "nifty": bench}).loc[panel.index]
    drivers = drivers.iloc[::-WEEK].iloc[::-1].pct_change(fill_method=None).iloc[1:]
    shares = {}
    for code, returns in weekly.items():
        ok = returns.notna() & drivers.notna().all(axis=1)
        design = np.column_stack([np.ones(ok.sum()), drivers[ok].to_numpy()])
        shares[code] = np.linalg.lstsq(design, returns[ok].to_numpy(), rcond=None)[0][1]
    return pd.Series(shares)


def resample_days(days: int, rng: np.random.Generator) -> np.ndarray:
    """Pick days in blocks, so that runs of good and bad days stay together.

    Args:
        days: Number of days in the window.
        rng: Random generator.

    Returns:
        Day positions, as many as in the window.
    """
    starts = rng.integers(days, size=int(np.ceil(days / BLOCK_DAYS)))
    return ((starts[:, None] + np.arange(BLOCK_DAYS)) % days).ravel()[:days]


def load_inputs(plan: str) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame, pd.Series]:
    """Load the fund values, benchmark, fund details and gold ETF for one plan.

    Args:
        plan: 'direct' or 'regular'.

    Returns:
        Fund values, Nifty 50 levels, fund details and gold values.
    """
    bench = load_benchmark()
    meta = screen.load_universe(plan)
    panel = screen.load_nav_panel(meta.index.tolist(), bench.index).dropna(axis=1, how="all")
    gold = screen.load_nav_panel([GOLD_ETF], bench.index)[GOLD_ETF]
    return panel, bench, meta.loc[panel.columns], gold


def start_positions(days: int) -> list[int]:
    """Return weekly start rows with 3 years before them and 1 year after."""
    return list(range(screen.LOOKBACK_DAYS - 1, days - screen.FORWARD_DAYS, WEEK))


def run_start(
    pos: int,
    panel: pd.DataFrame,
    bench: pd.Series,
    meta: pd.DataFrame,
    gold: pd.Series,
    gold_limit: float | None = None,
    bootstrap: int = 0,
) -> dict[str, object] | None:
    """Pick funds on one date with past data only, then hold them for a year.

    Args:
        pos: Row of the start date.
        panel: Fund values.
        bench: Nifty 50 levels.
        meta: Fund details.
        gold: Gold ETF values.
        gold_limit: Leave out funds with at least this gold share. None keeps all.
        bootstrap: Number of resampled years.

    Returns:
        The outcomes, or None if no valid basket exists.
    """
    rng = np.random.default_rng([screen.RANDOM_SEED, pos])
    removed = 0
    if gold_limit is not None:
        window = panel.iloc[pos - screen.LOOKBACK_DAYS + 1 : pos + 1]
        known = window.columns[window.notna().mean() >= screen.MIN_COVERAGE]
        share = gold_share(window[known], gold, bench)
        # Funds too new to measure are left out as well, so none can slip through as a peer.
        keep = share.index[share < gold_limit]
        removed = int((share >= gold_limit).sum())
        panel, meta = panel[keep], meta.loc[keep]

    result = screen.run_screen(panel, bench, meta, panel.index[pos])
    picks: list[str] = result["picks"]  # type: ignore[assignment]
    if len(picks) < screen.SHORTLIST_SIZE:
        return None

    alive = panel.columns[panel.iloc[pos].notna()]
    held = panel[alive].iloc[pos : pos + screen.FORWARD_DAYS + 1].ffill()
    paths = (held / held.iloc[0]).to_numpy()
    categories = meta.loc[alive, "category"].to_numpy()
    pick_at = alive.get_indexer(picks)
    pick_categories = [str(c) for c in categories[pick_at]]
    fair = fair_baskets(pick_categories, categories, rng)
    gated: pd.Index = result["gated"].index  # type: ignore[assignment]
    valid: np.ndarray = result["baskets"]  # type: ignore[assignment]
    valid = alive.get_indexer(gated)[valid[rng.integers(len(valid), size=N_BASKETS)]]

    def outcome(values: np.ndarray) -> dict[str, float]:
        """Compare the shortlist with single peers and both kinds of basket."""
        single = worst_falls(values)
        fair_paths = basket_paths(values, fair)
        valid_paths = basket_paths(values, valid)
        own = basket_paths(values, pick_at[None, :])
        fair_falls = worst_falls(fair_paths)
        own_fall = float(worst_falls(own)[0])
        return {
            "shortlist_return": float(own[-1, 0] - 1),
            "fair_return": float(np.median(fair_paths[-1]) - 1),
            "valid_return": float(np.median(valid_paths[-1]) - 1),
            "shortlist_fall": own_fall,
            "single_peer_fall": float(
                np.mean([np.median(single[categories == c]) for c in pick_categories])
            ),
            "fair_fall": float(np.median(fair_falls)),
            "valid_fall": float(np.median(worst_falls(valid_paths))),
            "beats_fair_share": float((fair_falls < own_fall).mean()),
        }

    row: dict[str, object] = {
        "start": panel.index[pos].date().isoformat(),
        **outcome(paths),
        "gold_heavy_removed": removed,
        "picks": "|".join(picks),
    }
    if bootstrap:
        moves = paths[1:] / paths[:-1]
        fair_gaps, return_gaps = [], []
        for _ in range(bootstrap):
            days = resample_days(len(moves), rng)
            path = np.vstack([np.ones(paths.shape[1]), moves[days].cumprod(axis=0)])
            again = outcome(path)
            fair_gaps.append(again["shortlist_fall"] - again["fair_fall"])
            return_gaps.append(again["shortlist_return"] - again["fair_return"])
        row["resampled_fall_gaps"] = fair_gaps
        row["resampled_return_gaps"] = return_gaps
    return row


def summarise(rows: pd.DataFrame) -> dict[str, float | int | str]:
    """Average the outcomes over all start dates, in percent or points."""
    fall_gap = rows["shortlist_fall"] - rows["fair_fall"]
    return_gap = rows["shortlist_return"] - rows["fair_return"]
    means = rows.select_dtypes("number").mean()
    names = [c for c in means.index if c.endswith(("_fall", "_return"))]
    return {
        "starts": len(rows),
        "first_start": str(rows["start"].iloc[0]),
        "last_start": str(rows["start"].iloc[-1]),
        **{f"{name}_pct": round(means[name] * 100, 2) for name in names},
        "gap_to_single_peers_pts": round(
            (rows["shortlist_fall"] - rows["single_peer_fall"]).mean() * 100, 2
        ),
        "gap_to_fair_pts": round(fall_gap.mean() * 100, 2),
        "gap_to_valid_pts": round((rows["shortlist_fall"] - rows["valid_fall"]).mean() * 100, 2),
        "smaller_fall_than_fair_pct": round((fall_gap > 0).mean() * 100, 1),
        "return_gap_to_fair_pts": round(return_gap.mean() * 100, 2),
        "higher_return_than_fair_pct": round((return_gap > 0).mean() * 100, 1),
        "fair_baskets_beaten_pct": round(rows["beats_fair_share"].mean() * 100, 1),
    }


def spread(values: list[float]) -> dict[str, float]:
    """Return the middle, the 5th to 95th percentile range and the share above zero."""
    low, high = np.percentile(values, RANGE_SHOWN)
    return {
        "middle_pts": round(float(np.median(values)) * 100, 2),
        "low_pts": round(float(low) * 100, 2),
        "high_pts": round(float(high) * 100, 2),
        "above_zero_pct": round(float((np.array(values) > 0).mean()) * 100, 1),
    }


def dividend_check(panel: pd.DataFrame, meta: pd.DataFrame, bench: pd.Series) -> dict[str, object]:
    """Rerun today's screen with an index fund that keeps dividends as the benchmark."""
    fund = screen.load_nav_panel([INDEX_FUND], bench.index)[INDEX_FUND].ffill().bfill()
    end = panel.index[-1]
    base = set(screen.run_screen(panel, bench, meta, end)["picks"])  # type: ignore[call-overload]
    other = set(screen.run_screen(panel, fund, meta, end)["picks"])  # type: ignore[call-overload]
    years = (end - panel.index[-screen.LOOKBACK_DAYS]).days / 365.25

    def growth(series: pd.Series) -> float:
        """Yearly growth over the lookback."""
        return float((series.iloc[-1] / series.iloc[-screen.LOOKBACK_DAYS]) ** (1 / years) - 1)

    return {
        "same_funds_of_5": len(base & other),
        "nifty_price_3y_pct": round(growth(bench) * 100, 2),
        "index_fund_3y_pct": round(growth(fund) * 100, 2),
    }


def main() -> None:
    """Run every test and save the results."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    direct = load_inputs("direct")
    regular = load_inputs("regular")
    starts = start_positions(len(direct[0]))
    runs = {
        "all_funds": (direct, None, N_BOOTSTRAP),
        "measurable_funds": (direct, NO_GOLD_LIMIT, 0),
        **{f"without_gold_{round(x * 100)}": (direct, x, 0) for x in GOLD_LIMITS},
        "regular_plans": (regular, None, 0),
    }
    summary: dict[str, object] = {}
    tables = []
    with ProcessPoolExecutor(WORKERS) as pool:
        for name, ((panel, bench, meta, gold), limit, repeats) in runs.items():
            job = partial(
                run_start,
                panel=panel,
                bench=bench,
                meta=meta,
                gold=gold,
                gold_limit=limit,
                bootstrap=repeats,
            )
            done = [row for row in pool.map(job, starts, chunksize=4) if row]
            if repeats:
                for kind in ("fall", "return"):
                    values = [v for row in done for v in row.pop(f"resampled_{kind}_gaps")]
                    summary[f"resampled_year_{kind}_gap"] = spread(values)
            if not done:
                summary[name] = {"starts": 0, "starts_without_a_basket": len(starts)}
                continue
            rows = pd.DataFrame(done)
            summary[name] = {
                **summarise(rows),
                "starts_without_a_basket": len(starts) - len(rows),
                "gold_heavy_removed_avg": round(float(rows["gold_heavy_removed"].mean()), 1),
            }
            tables.append(rows.assign(test=name))
            logger.info("%s: %s", name, json.dumps(summary[name]))

    panel, bench, meta, gold = direct
    summary["dividends"] = dividend_check(panel, meta, bench)
    window = panel.iloc[-screen.LOOKBACK_DAYS :]
    picks = pd.read_csv(screen.OUTPUT_DIR / "shortlist.csv", dtype={"scheme_code": str})
    shares = gold_share(window[picks["scheme_code"]], gold, bench)
    summary["gold_share_of_picks"] = shares.round(3).to_dict()
    pd.concat(tables).round(6).to_csv(WINDOWS_FILE, index=False)
    RESULTS_FILE.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    logger.info("%s", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
