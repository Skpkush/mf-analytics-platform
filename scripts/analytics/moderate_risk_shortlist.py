"""
================================================================
Analysis: Which 5 funds should an advisor shortlist for a
moderate-risk client?
================================================================
Screens real AMFI Direct-Growth schemes on 5 years of daily NAV,
then tests the method out of sample.

Method (all thresholds are fixed constants, not tuned on results):
    1. Universe  : open-ended Direct-Growth schemes in seven
                   categories that suit a moderate mandate.
    2. Risk gate : volatility, drawdown and beta capped relative to
                   the Nifty 50 over the same window.
    3. Score     : percentile blend of consistency, Sortino,
                   drawdown and downside capture. Raw return is
                   deliberately not a direct input.
    4. Selection : the highest-scoring valid basket of five. A valid
                   basket respects category and AMC limits and a
                   correlation cap, and its average beta sits in a
                   moderate band, so it is neither one bet held five
                   times nor a conservative portfolio by another name.
    5. Evidence  : walk-forward test against same-category peers, a
                   return-chasing rule and random valid baskets, plus
                   sensitivity checks.

This is a historical screen for an analytics portfolio. It is not
investment advice. It cannot see expense ratio, AUM, holdings, credit
quality or manager tenure, so an advisor must check those separately.

Usage:
    python scripts/analytics/moderate_risk_shortlist.py
================================================================
"""

from __future__ import annotations

import json
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = PROJECT_ROOT / "data" / "raw"
OUTPUT_DIR = PROJECT_ROOT / "docs" / "analysis" / "moderate_risk"

NAV_HISTORY_FILE = DATA_RAW / "amfi_nav_history_20260601.parquet"
SNAPSHOT_FILE = DATA_RAW / "amfi_nav_current_20260529.parquet"
BENCHMARK_FILE = DATA_RAW / "yahoo_benchmark_20260529.parquet"
BENCHMARK_TICKER = "^NSEI"

# Categories that can plausibly sit in a moderate mandate.
ELIGIBLE_CATEGORIES: dict[str, str] = {
    "Hybrid Scheme - Dynamic Asset Allocation or Balanced Advantage": "Balanced Advantage",
    "Hybrid Scheme - Equity Savings": "Equity Savings",
    "Hybrid Scheme - Multi Asset Allocation": "Multi Asset",
    "Hybrid Scheme - Conservative Hybrid Fund": "Conservative Hybrid",
    "Debt Scheme - Corporate Bond Fund": "Corporate Bond",
    "Debt Scheme - Banking and PSU Fund": "Banking & PSU",
    "Debt Scheme - Short Duration Fund": "Short Duration",
}

TRADING_DAYS = 252
DAYS_PER_YEAR = 365.25
LOOKBACK_DAYS = 3 * TRADING_DAYS
FORWARD_DAYS = TRADING_DAYS
ROLLING_WINDOW = TRADING_DAYS
MIN_COVERAGE = 0.95
FFILL_LIMIT = 5
RISK_FREE_RATE = 0.065  # RBI repo basis, matches Fact_Returns

# Moderate-risk gate, relative to the Nifty 50 over the same window.
MAX_VOL_RATIO = 0.60
MAX_DRAWDOWN_RATIO = 0.60
MAX_BETA = 0.60
MIN_VOL_ANNUAL = 0.015  # Below this a fund behaves like cash.
MAX_DAILY_MOVE = 0.10  # A larger one-day move signals a NAV break or a merger.

SCORE_WEIGHTS: dict[str, float] = {
    "consistency": 0.30,
    "sortino": 0.30,
    "max_drawdown": 0.20,
    "downside_capture": 0.20,
}
HIGHER_IS_BETTER: dict[str, bool] = {
    "consistency": True,
    "sortino": True,
    "max_drawdown": True,  # Drawdowns are negative, so nearer zero ranks higher.
    "downside_capture": False,
}

SHORTLIST_SIZE = 5
MAX_PER_CATEGORY = 2
MAX_PER_AMC = 1
MAX_PAIR_CORRELATION = 0.85

# Without this band the score drifts to the cautious end: the first pass
# landed at basket beta 0.22, which is a conservative client, not a moderate one.
BASKET_BETA_MIN = 0.30
BASKET_BETA_MAX = 0.50

N_WEIGHT_TRIALS = 500
N_RANDOM_BASKETS = 300
GATE_SENSITIVITY = 0.20
RANDOM_SEED = 42

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
logger = logging.getLogger("moderate_risk")


@dataclass(frozen=True)
class GateConfig:
    """Risk-gate limits, relative to the benchmark."""

    max_vol_ratio: float = MAX_VOL_RATIO
    max_drawdown_ratio: float = MAX_DRAWDOWN_RATIO
    max_beta: float = MAX_BETA


# ----------------------------------------------------------------
# Universe
# ----------------------------------------------------------------
def extract_category(scheme_type: str) -> str | None:
    """Return the friendly category for an AMFI scheme type, if eligible.

    Args:
        scheme_type: Raw AMFI text, e.g. 'Open Ended Schemes(Debt Scheme - Gilt Fund)'.

    Returns:
        Friendly category label, or None if the scheme is outside the mandate.
    """
    match = re.fullmatch(r"Open Ended Schemes\((.+)\)", str(scheme_type).strip())
    return ELIGIBLE_CATEGORIES.get(match.group(1).strip()) if match else None


def is_plan_growth(name: str, plan: str = "direct") -> bool:
    """Return True for a growth option on the requested plan.

    Args:
        name: AMFI scheme name.
        plan: 'direct' or 'regular'.

    Returns:
        True when the name is a plain growth option of that plan.
    """
    low = name.lower()
    if re.search(r"idcw|dividend|bonus|payout|reinvest|segregated|institutional", low):
        return False
    if "growth" not in low:
        return False
    has_direct = "direct" in low
    return has_direct if plan == "direct" else not has_direct


def load_universe(plan: str = "direct") -> pd.DataFrame:
    """Load scheme metadata for one plan inside the eligible categories.

    Args:
        plan: 'direct' or 'regular'.

    Returns:
        Frame indexed by scheme_code with name, amc and category columns.
    """
    snap = pd.read_parquet(SNAPSHOT_FILE, columns=["scheme_code", "scheme_name", "amc", "scheme_type"])
    snap["category"] = snap["scheme_type"].map(extract_category)
    snap = snap[snap["category"].notna()]
    snap = snap[snap["scheme_name"].map(lambda n: is_plan_growth(n, plan))]
    return snap.drop(columns="scheme_type").set_index("scheme_code").sort_index()


def load_benchmark() -> pd.Series:
    """Load the Nifty 50 close on its own trading calendar.

    Returns:
        Benchmark level indexed by naive normalized dates.
    """
    bench = pd.read_parquet(BENCHMARK_FILE, columns=["date", "close", "ticker"])
    bench = bench[bench["ticker"] == BENCHMARK_TICKER].copy()
    bench["date"] = pd.to_datetime(bench["date"]).dt.tz_localize(None).dt.normalize()
    return bench.drop_duplicates("date").set_index("date")["close"].sort_index()


def load_nav_panel(codes: list[str], calendar: pd.DatetimeIndex) -> pd.DataFrame:
    """Build a dates-by-scheme NAV panel on the benchmark trading calendar.

    Non-positive NAVs are dropped because they are placeholder rows.

    Args:
        codes: Scheme codes to load.
        calendar: Benchmark trading dates.

    Returns:
        Wide NAV frame, forward-filled across short gaps only.
    """
    hist = pd.read_parquet(
        NAV_HISTORY_FILE,
        columns=["scheme_code", "nav", "date"],
        filters=[("scheme_code", "in", codes)],
    )
    hist = hist[hist["nav"] > 0]
    wide = hist.pivot_table(index="date", columns="scheme_code", values="nav", aggfunc="last")
    wide = wide.reindex(wide.index.union(calendar)).sort_index().ffill(limit=FFILL_LIMIT)
    return wide.reindex(calendar)


# ----------------------------------------------------------------
# Metrics
# ----------------------------------------------------------------
def max_drawdown(prices: pd.DataFrame | pd.Series) -> pd.Series | float:
    """Return the worst peak-to-trough decline.

    Args:
        prices: Price series or frame.

    Returns:
        Max drawdown as a negative fraction, per column for a frame.
    """
    return (prices / prices.cummax() - 1).min()


def fund_metrics(
    window: pd.DataFrame,
    bench: pd.Series,
    categories: pd.Series,
    panel: pd.DataFrame,
) -> pd.DataFrame:
    """Compute risk and quality metrics for each fund over one window.

    Args:
        window: NAV panel for the lookback, after coverage filtering.
        bench: Benchmark level aligned to `window.index`.
        categories: Category label per scheme code.
        panel: Full NAV panel up to the window end, used for rolling peers.

    Returns:
        One row per fund with volatility, drawdown, beta, CAGR, Sortino,
        downside capture, consistency and the largest one-day move.
    """
    rets = window.pct_change(fill_method=None)
    bench_rets = bench.pct_change()
    years = (window.index[-1] - window.index[0]).days / DAYS_PER_YEAR

    out = pd.DataFrame(index=window.columns)
    first = window.apply(lambda col: col.dropna().iloc[0])
    last = window.apply(lambda col: col.dropna().iloc[-1])
    out["cagr"] = (last / first) ** (1 / years) - 1
    out["volatility"] = rets.std() * np.sqrt(TRADING_DAYS)
    out["max_drawdown"] = max_drawdown(window)
    out["max_daily_move"] = rets.abs().max()

    bench_var = bench_rets.var()
    out["beta"] = rets.apply(lambda col: col.cov(bench_rets)) / bench_var

    downside = rets.where(rets < 0, 0.0)
    downside_dev = np.sqrt((downside**2).mean()) * np.sqrt(TRADING_DAYS)
    out["sortino"] = (out["cagr"] - RISK_FREE_RATE) / downside_dev.replace(0, np.nan)

    down_days = bench_rets < 0
    out["downside_capture"] = rets[down_days].mean() / bench_rets[down_days].mean()

    rolling = panel.loc[: window.index[-1]]
    rolling = (rolling / rolling.shift(ROLLING_WINDOW) - 1).loc[window.index]
    peer_median = rolling.T.groupby(categories).transform("median").T
    valid = rolling.notna() & peer_median.notna()
    out["consistency"] = (rolling > peer_median).where(valid).mean()
    return out


def apply_gate(metrics: pd.DataFrame, bench: pd.Series, gate: GateConfig) -> pd.Series:
    """Return a mask of funds that pass the moderate-risk gate.

    Args:
        metrics: Output of `fund_metrics`.
        bench: Benchmark level over the same window.
        gate: Limits relative to the benchmark.

    Returns:
        Boolean mask indexed like `metrics`.
    """
    bench_vol = bench.pct_change().std() * np.sqrt(TRADING_DAYS)
    bench_dd = float(max_drawdown(bench))
    return (
        metrics["volatility"].between(MIN_VOL_ANNUAL, gate.max_vol_ratio * bench_vol)
        & (metrics["max_drawdown"] >= gate.max_drawdown_ratio * bench_dd)
        & (metrics["beta"] <= gate.max_beta)
        & (metrics["max_daily_move"] <= MAX_DAILY_MOVE)
    )


def score_funds(metrics: pd.DataFrame, weights: dict[str, float] | None = None) -> pd.Series:
    """Blend percentile ranks into one score between 0 and 100.

    Args:
        metrics: Gate-passing funds.
        weights: Metric weights, defaulting to SCORE_WEIGHTS.

    Returns:
        Score per fund.
    """
    weights = weights or SCORE_WEIGHTS
    score = pd.Series(0.0, index=metrics.index)
    for metric, weight in weights.items():
        score += weight * metrics[metric].rank(pct=True, ascending=HIGHER_IS_BETTER[metric])
    return score * 100


def enumerate_baskets(
    gated: pd.DataFrame,
    meta: pd.DataFrame,
    returns: pd.DataFrame,
    size: int = SHORTLIST_SIZE,
) -> np.ndarray:
    """List every valid basket of funds from the gate-passing set.

    Args:
        gated: Gate-passing funds, including a beta column.
        meta: Scheme metadata with amc and category.
        returns: Daily returns used for the pairwise correlation cap.
        size: Basket size.

    Returns:
        Integer array of shape (n_baskets, size), holding row positions in `gated`.
    """
    codes = gated.index.tolist()
    cats = meta.loc[codes, "category"].to_numpy()
    amcs = meta.loc[codes, "amc"].to_numpy()
    betas = gated["beta"].to_numpy()
    corr = returns[codes].corr().to_numpy()
    compatible = (corr <= MAX_PAIR_CORRELATION) & (amcs[:, None] != amcs[None, :])

    baskets: list[tuple[int, ...]] = []

    def extend(combo: tuple[int, ...], start: int) -> None:
        """Depth-first search over compatible funds."""
        if len(combo) == size:
            if BASKET_BETA_MIN <= betas[list(combo)].mean() <= BASKET_BETA_MAX:
                baskets.append(combo)
            return
        for pos in range(start, len(codes)):
            if not all(compatible[pos, member] for member in combo):
                continue
            if sum(cats[member] == cats[pos] for member in combo) >= MAX_PER_CATEGORY:
                continue
            extend((*combo, pos), pos + 1)

    extend((), 0)
    return np.array(baskets, dtype=int).reshape(-1, size)


def best_basket(baskets: np.ndarray, scores: pd.Series) -> list[str]:
    """Return the valid basket with the highest total score, best fund first.

    Args:
        baskets: Output of `enumerate_baskets`.
        scores: Score per fund, in the same order used to build `baskets`.

    Returns:
        Selected scheme codes, or an empty list if no basket is valid.
    """
    if len(baskets) == 0:
        return []
    values = scores.to_numpy()
    best = baskets[values[baskets].sum(axis=1).argmax()]
    return scores.iloc[best].sort_values(ascending=False).index.tolist()


def run_screen(
    panel: pd.DataFrame,
    bench: pd.Series,
    meta: pd.DataFrame,
    end: pd.Timestamp,
    gate: GateConfig | None = None,
    weights: dict[str, float] | None = None,
) -> dict[str, object]:
    """Run the whole screen as of one date, using only earlier data.

    Args:
        panel: Full NAV panel.
        bench: Full benchmark series.
        meta: Scheme metadata.
        end: As-of date.
        gate: Risk-gate limits.
        weights: Score weights.

    Returns:
        Dict with the funnel counts, metrics, scores and picks.
    """
    history = panel.loc[:end]
    window = history.iloc[-LOOKBACK_DAYS:]
    bench_window = bench.loc[window.index]

    alive = window.iloc[-1].notna()
    covered = window.notna().mean() >= MIN_COVERAGE
    window = window.loc[:, alive & covered]

    metrics = fund_metrics(window, bench_window, meta["category"].reindex(history.columns), history)
    passed = apply_gate(metrics, bench_window, gate or GateConfig())
    gated = metrics[passed]
    scores = score_funds(gated, weights)
    baskets = enumerate_baskets(gated, meta, window.pct_change(fill_method=None))
    picks = best_basket(baskets, scores)
    return {
        "n_in_scope": int(panel.shape[1]),
        "n_history": int(window.shape[1]),
        "n_gate": int(passed.sum()),
        "metrics": metrics,
        "gated": gated,
        "scores": scores,
        "baskets": baskets,
        "picks": picks,
    }


# ----------------------------------------------------------------
# Evidence
# ----------------------------------------------------------------
def basket_outcome(panel: pd.DataFrame, codes: list[str], start: int, end: int) -> tuple[float, float]:
    """Return buy-and-hold return and max drawdown of an equal-weight basket.

    Args:
        panel: NAV panel.
        codes: Basket members.
        start: Start row position.
        end: End row position.

    Returns:
        (total return, max drawdown), both as fractions.
    """
    held = panel[codes].iloc[start : end + 1].ffill()
    value = (held / held.iloc[0]).mean(axis=1)
    return float(value.iloc[-1] - 1), float(max_drawdown(value))


def walk_forward(panel: pd.DataFrame, bench: pd.Series, meta: pd.DataFrame) -> pd.DataFrame:
    """Test the method monthly on data it never saw.

    Each month-end with 3Y of history and 1Y of future data is a formation
    date. The shortlist is compared with (a) same-category peers at the same
    category mix, (b) the five highest trailing 1Y return funds that pass the
    gate and (c) random valid baskets, which show whether the score adds
    anything beyond the rules. Forward windows overlap, so hit rates overstate
    independence.

    Args:
        panel: NAV panel.
        bench: Benchmark level.
        meta: Scheme metadata.

    Returns:
        One row per formation date.
    """
    month_ends = pd.Series(panel.index, index=panel.index).groupby(panel.index.to_period("M")).last()
    rng = np.random.default_rng(RANDOM_SEED)
    rows: list[dict[str, object]] = []
    for formation in month_ends:
        pos = panel.index.get_loc(formation)
        if pos + 1 < LOOKBACK_DAYS or pos + FORWARD_DAYS >= len(panel):
            continue
        result = run_screen(panel, bench, meta, formation)
        picks: list[str] = result["picks"]  # type: ignore[assignment]
        if len(picks) < SHORTLIST_SIZE:
            continue
        exit_pos = pos + FORWARD_DAYS
        ret, dd = basket_outcome(panel, picks, pos, exit_pos)

        # Peers are every fund alive at formation, including later closures.
        alive = panel.iloc[pos].notna()
        peer_rets: list[float] = []
        peer_dds: list[float] = []
        for code in picks:
            cat = meta.at[code, "category"]
            peers = meta.index[(meta["category"] == cat) & alive.reindex(meta.index, fill_value=False)]
            outcomes = [basket_outcome(panel, [p], pos, exit_pos) for p in peers]
            peer_rets.append(float(np.median([o[0] for o in outcomes])))
            peer_dds.append(float(np.median([o[1] for o in outcomes])))

        trailing = panel.iloc[pos] / panel.iloc[pos - TRADING_DAYS] - 1
        gated_index: pd.Index = result["gated"].index  # type: ignore[assignment]
        chasers = trailing.reindex(gated_index).nlargest(SHORTLIST_SIZE).index.tolist()
        chase_ret, chase_dd = basket_outcome(panel, chasers, pos, exit_pos)

        baskets: np.ndarray = result["baskets"]  # type: ignore[assignment]
        sample = baskets[rng.integers(len(baskets), size=N_RANDOM_BASKETS)]
        random_outcomes = [
            basket_outcome(panel, [gated_index[i] for i in row], pos, exit_pos) for row in sample
        ]
        random_rets = np.array([o[0] for o in random_outcomes])
        random_dds = np.array([o[1] for o in random_outcomes])

        rows.append({
            "formation": formation.date().isoformat(),
            "shortlist_return": ret,
            "peer_return": float(np.mean(peer_rets)),
            "chaser_return": chase_ret,
            "shortlist_drawdown": dd,
            "peer_drawdown": float(np.mean(peer_dds)),
            "chaser_drawdown": chase_dd,
            "random_return": float(np.median(random_rets)),
            "random_drawdown": float(np.median(random_dds)),
            "return_percentile": float((random_rets < ret).mean()),
            "drawdown_percentile": float((random_dds < dd).mean()),
            "n_valid_baskets": len(baskets),
            "picks": "|".join(picks),
        })
    return pd.DataFrame(rows)


def weight_sensitivity(
    gated: pd.DataFrame,
    baskets: np.ndarray,
    base_picks: list[str],
) -> dict[str, object]:
    """Measure how stable the shortlist is under random score weights.

    Args:
        gated: Gate-passing funds.
        baskets: Valid baskets from `enumerate_baskets`.
        base_picks: The published shortlist.

    Returns:
        Appearance rate per pick and the mean overlap with the shortlist.
    """
    rng = np.random.default_rng(RANDOM_SEED)
    names = list(SCORE_WEIGHTS)
    hits = pd.Series(0, index=base_picks, dtype=int)
    overlaps: list[int] = []
    for draw in rng.dirichlet(np.ones(len(names)), N_WEIGHT_TRIALS):
        picks = best_basket(baskets, score_funds(gated, dict(zip(names, draw))))
        common = set(picks) & set(base_picks)
        overlaps.append(len(common))
        hits.loc[list(common)] += 1
    return {
        "trials": N_WEIGHT_TRIALS,
        "mean_overlap_of_5": float(np.mean(overlaps)),
        "appearance_rate": (hits / N_WEIGHT_TRIALS).round(3).to_dict(),
    }


def gate_sensitivity(
    panel: pd.DataFrame,
    bench: pd.Series,
    meta: pd.DataFrame,
    end: pd.Timestamp,
    base_picks: list[str],
) -> dict[str, dict[str, int]]:
    """Count shortlist overlap when every gate limit moves by the stated share.

    A tighter gate can leave no valid basket, because the basket beta floor
    still applies. That is a limit of the rules, so it is reported as zero
    valid baskets rather than as a change of funds.

    Args:
        panel: NAV panel.
        bench: Benchmark level.
        meta: Scheme metadata.
        end: As-of date.
        base_picks: The published shortlist.

    Returns:
        Valid basket count and overlap for the tighter and looser gate.
    """
    out: dict[str, dict[str, int]] = {}
    for label, factor in (("tighter", 1 - GATE_SENSITIVITY), ("looser", 1 + GATE_SENSITIVITY)):
        gate = GateConfig(MAX_VOL_RATIO * factor, MAX_DRAWDOWN_RATIO * factor, MAX_BETA * factor)
        result = run_screen(panel, bench, meta, end, gate)
        picks: list[str] = result["picks"]  # type: ignore[assignment]
        out[label] = {
            "valid_baskets": len(result["baskets"]),  # type: ignore[arg-type]
            "overlap_of_5": len(set(picks) & set(base_picks)),
        }
    return out


def base_name(name: str) -> str:
    """Strip plan and option wording so Direct and Regular plans can be matched.

    Args:
        name: AMFI scheme name.

    Returns:
        Lower-case fund name without plan words or punctuation.
    """
    text = re.sub(r"direct|regular|plan|growth|option|-|\(|\)", " ", name.lower())
    return " ".join(text.split())


def regular_plan_check(bench: pd.Series, end: pd.Timestamp, direct_picks: pd.Series) -> dict[str, object]:
    """Rerun the screen on Regular plans, which a distributor would sell.

    Args:
        bench: Benchmark level.
        end: As-of date.
        direct_picks: Names of the Direct-plan shortlist.

    Returns:
        Number of underlying funds shared with the Direct-plan shortlist.
    """
    meta = load_universe("regular")
    panel = load_nav_panel(meta.index.tolist(), bench.index)
    panel = panel.dropna(axis=1, how="all")
    meta = meta.loc[panel.columns]
    result = run_screen(panel, bench, meta, end)
    picks: list[str] = result["picks"]  # type: ignore[assignment]
    regular = {base_name(meta.at[c, "scheme_name"]) for c in picks}
    direct = {base_name(n) for n in direct_picks}
    return {"shared_funds_of_5": len(regular & direct)}


def summarise_walk_forward(wf: pd.DataFrame) -> dict[str, float | int]:
    """Summarise the walk-forward table.

    Args:
        wf: Output of `walk_forward`.

    Returns:
        Means and win rates, in percent.
    """
    return {
        "windows": int(len(wf)),
        "first_formation": str(wf["formation"].iloc[0]),
        "last_formation": str(wf["formation"].iloc[-1]),
        "shortlist_return_pct": round(wf["shortlist_return"].mean() * 100, 2),
        "peer_return_pct": round(wf["peer_return"].mean() * 100, 2),
        "chaser_return_pct": round(wf["chaser_return"].mean() * 100, 2),
        "shortlist_drawdown_pct": round(wf["shortlist_drawdown"].mean() * 100, 2),
        "peer_drawdown_pct": round(wf["peer_drawdown"].mean() * 100, 2),
        "chaser_drawdown_pct": round(wf["chaser_drawdown"].mean() * 100, 2),
        "random_return_pct": round(wf["random_return"].mean() * 100, 2),
        "random_drawdown_pct": round(wf["random_drawdown"].mean() * 100, 2),
        "avg_return_percentile": round(wf["return_percentile"].mean() * 100, 1),
        "avg_drawdown_percentile": round(wf["drawdown_percentile"].mean() * 100, 1),
        "beat_peers_return_pct": round((wf["shortlist_return"] > wf["peer_return"]).mean() * 100, 1),
        "shallower_than_peers_pct": round(
            (wf["shortlist_drawdown"] > wf["peer_drawdown"]).mean() * 100, 1
        ),
        "beat_chasers_return_pct": round((wf["shortlist_return"] > wf["chaser_return"]).mean() * 100, 1),
        "shallower_than_chasers_pct": round(
            (wf["shortlist_drawdown"] > wf["chaser_drawdown"]).mean() * 100, 1
        ),
    }


def main() -> None:
    """Run the screen, the tests, and write the output files."""
    try:
        bench = load_benchmark()
        meta = load_universe("direct")
        logger.info("Direct-Growth schemes in scope: %s", len(meta))
        panel = load_nav_panel(meta.index.tolist(), bench.index)
    except (OSError, ValueError, KeyError) as exc:
        logger.error("Could not load input data: %s", exc)
        raise SystemExit(1) from exc

    panel = panel.dropna(axis=1, how="all")
    meta = meta.loc[panel.columns]
    as_of = panel.index[-1]

    result = run_screen(panel, bench, meta, as_of)
    picks: list[str] = result["picks"]  # type: ignore[assignment]
    metrics: pd.DataFrame = result["metrics"]  # type: ignore[assignment]
    gated: pd.DataFrame = result["gated"]  # type: ignore[assignment]
    scores: pd.Series = result["scores"]  # type: ignore[assignment]
    if len(picks) < SHORTLIST_SIZE:
        raise SystemExit(f"Only {len(picks)} funds selected; the limits are too tight.")

    window = panel.iloc[-LOOKBACK_DAYS:]
    returns = window[metrics.index].pct_change(fill_method=None)
    bench_window = bench.loc[window.index]

    shortlist = metrics.loc[picks].copy()
    shortlist.insert(0, "category", meta.loc[picks, "category"])
    shortlist.insert(0, "amc", meta.loc[picks, "amc"])
    shortlist.insert(0, "scheme_name", meta.loc[picks, "scheme_name"])
    shortlist["score"] = scores.loc[picks]
    shortlist = shortlist.drop(columns="max_daily_move")
    shortlist.insert(0, "rank", range(1, len(picks) + 1))

    wf = walk_forward(panel, bench, meta)
    pick_corr = returns[picks].corr()
    off_diagonal = pick_corr.values[np.triu_indices(len(picks), k=1)]
    basket_return, basket_dd = basket_outcome(panel, picks, len(panel) - LOOKBACK_DAYS, len(panel) - 1)
    basket_years = (window.index[-1] - window.index[0]).days / DAYS_PER_YEAR

    summary = {
        "as_of": as_of.date().isoformat(),
        "lookback_trading_days": LOOKBACK_DAYS,
        "funnel": {
            "categories": len(ELIGIBLE_CATEGORIES),
            "direct_growth_schemes": int(result["n_in_scope"]),
            "full_3y_history": int(result["n_history"]),
            "passed_risk_gate": int(result["n_gate"]),
            "valid_baskets": int(len(result["baskets"])),  # type: ignore[arg-type]
            "shortlisted": len(picks),
        },
        "nifty": {
            "volatility_pct": round(float(bench_window.pct_change().std() * np.sqrt(TRADING_DAYS)) * 100, 2),
            "max_drawdown_pct": round(float(max_drawdown(bench_window)) * 100, 2),
        },
        "basket_3y": {
            "avg_beta": round(float(metrics.loc[picks, "beta"].mean()), 3),
            "cagr_pct": round(((1 + basket_return) ** (1 / basket_years) - 1) * 100, 2),
            "max_drawdown_pct": round(basket_dd * 100, 2),
            "max_pair_correlation": round(float(off_diagonal.max()), 3),
            "avg_pair_correlation": round(float(off_diagonal.mean()), 3),
        },
        "walk_forward": summarise_walk_forward(wf),
        "weight_sensitivity": weight_sensitivity(gated, result["baskets"], picks),
        "gate_sensitivity": gate_sensitivity(panel, bench, meta, as_of, picks),
        "regular_plan_check": regular_plan_check(bench, as_of, meta.loc[picks, "scheme_name"]),
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    shortlist.round(4).to_csv(OUTPUT_DIR / "shortlist.csv", index_label="scheme_code")
    wf.round(4).to_csv(OUTPUT_DIR / "walk_forward.csv", index=False)
    (OUTPUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    logger.info("Funnel: %s", summary["funnel"])
    logger.info("Shortlist:\n%s", shortlist[["scheme_name", "category", "cagr", "volatility", "max_drawdown", "beta", "score"]].to_string())
    logger.info("Summary: %s", json.dumps(summary, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
