"""The dependency map (PLAN 8.2, preregistration 8.2): every upstream-to-downstream pair tested
with the week-shift null, one Benjamini-Hochberg run, window choice by AUC, and the calibration.

Times are minutes since the Unix epoch. Called by tests/test_dep_map.py and the step 4.3 runner.
Pure functions over events already built by `analysis.deps.events`; no database access here.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import stats

from analysis.deps.events import Event, is_shock
from analysis.deps.shift_test import MIN_SHIFT_WEEKS, WEEK, shift_test

MIN_EVENTS = 5  # n_u and n_d, the only filter before testing
FDR = 0.05
WINDOWS = (15, 30, 60)


@dataclass(frozen=True)
class Pair:
    upstream: str
    downstream: str
    n_u: int
    n_d: int
    hits: int
    p_null: float
    p_value: float
    lift: float
    overdispersed: bool


def starts_by_service(
    events: Iterable[Event], period_start: int, weeks: int
) -> dict[str, list[int]]:
    """First-post times of impact >= minor events inside the period."""
    end = period_start + weeks * WEEK
    out: dict[str, list[int]] = {}
    for e in events:
        if e.impact != "none" and period_start <= e.start < end:
            out.setdefault(e.service, []).append(e.start)
    return out


def run_pairs(
    starts: Mapping[str, Sequence[int]],
    upstreams: Collection[str],
    downstreams: Collection[str],
    busy: Mapping[int, set[str]],
    period_start: int,
    weeks: int,
    window: int,
    shifted: Mapping[str, int] | None = None,
) -> list[Pair]:
    """All pairs with at least MIN_EVENTS events on each side after shock hours are removed.

    `shifted` maps a downstream to a whole number of weeks to move it by: the calibration
    (real series against real series, dependency destroyed), never used for the published map.
    """
    span = weeks * WEEK
    out: list[Pair] = []
    for u in sorted(upstreams):
        mine = np.array(
            [t for t in starts.get(u, ()) if not is_shock(t, busy, (u,))], dtype=np.int64
        )
        if mine.size < MIN_EVENTS:
            continue
        for d in sorted(set(downstreams) - {u}):
            theirs = np.array(
                [t for t in starts.get(d, ()) if not is_shock(t, busy, (u,))], dtype=np.int64
            )
            if theirs.size < MIN_EVENTS:
                continue
            if shifted and d in shifted:
                theirs = (theirs - period_start + shifted[d] * WEEK) % span + period_start
            result = shift_test(mine, [theirs], period_start, weeks, window)
            out.append(
                Pair(
                    u,
                    d,
                    int(mine.size),
                    int(theirs.size),
                    result.hits,
                    result.p_null,
                    result.p_value,
                    result.lift,
                    result.overdispersed,
                )  # fmt: skip
            )
    return out


def benjamini_hochberg(p_values: Sequence[float], q: float = FDR) -> list[bool]:
    """True where the hypothesis is rejected at false discovery rate q (one run, m = len)."""
    m = len(p_values)
    order = np.argsort(p_values)
    below = [p_values[i] <= q * (rank + 1) / m for rank, i in enumerate(order)]
    cutoff = max((rank for rank, ok in enumerate(below) if ok), default=-1)
    rejected = [False] * m
    for rank in range(cutoff + 1):
        rejected[int(order[rank])] = True
    return rejected


def auc_of_stated(pairs: Sequence[Pair], stated: Collection[tuple[str, str]]) -> float | None:
    """Chance that a provider-stated pair has a smaller p-value than an unstated one (ties 1/2).
    None when there is no stated pair, or no unstated pair, among the tested ones."""
    labels = np.array([(p.upstream, p.downstream) in stated for p in pairs])
    if labels.sum() == 0 or labels.all():
        return None
    ranks = stats.rankdata([-p.p_value for p in pairs])  # a smaller p gets a larger rank
    n_pos, n_neg = int(labels.sum()), int((~labels).sum())
    return float((ranks[labels].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def choose_window(
    starts: Mapping[str, Sequence[int]],
    upstreams: Collection[str],
    downstreams: Collection[str],
    busy: Mapping[int, set[str]],
    period_start: int,
    weeks: int,
    stated: Collection[tuple[str, str]],
    windows: Sequence[int] = WINDOWS,
) -> tuple[int | None, dict[int, float | None]]:
    """The window with the highest AUC (the narrower wins a tie), and every window's AUC."""
    aucs = {
        w: auc_of_stated(
            run_pairs(starts, upstreams, downstreams, busy, period_start, weeks, w), stated
        )
        for w in windows
    }
    scored = {w: a for w, a in aucs.items() if a is not None}
    return (max(scored, key=lambda w: (scored[w], -w)) if scored else None), aucs


def calibration(
    starts: Mapping[str, Sequence[int]],
    upstreams: Collection[str],
    downstreams: Collection[str],
    busy: Mapping[int, set[str]],
    period_start: int,
    weeks: int,
    window: int,
    seed: int,
) -> dict[str, float]:
    """Move every downstream by its own random whole number of weeks and run the map again.
    With the dependency destroyed, about FDR of the tests should still be rejected at most."""
    rng = np.random.default_rng(seed)
    moves = {
        d: int(rng.integers(MIN_SHIFT_WEEKS, weeks - MIN_SHIFT_WEEKS + 1)) for d in downstreams
    }
    pairs = run_pairs(starts, upstreams, downstreams, busy, period_start, weeks, window, moves)
    rejected = benjamini_hochberg([p.p_value for p in pairs])
    return {
        "m": float(len(pairs)),
        "rejected": float(sum(rejected)),
        "share_p_below_005": float(np.mean([p.p_value < 0.05 for p in pairs])) if pairs else 0.0,
    }
