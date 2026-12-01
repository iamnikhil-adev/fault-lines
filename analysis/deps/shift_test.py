"""Week-shift dependency test (PLAN 8.2; pooled form in preregistration.md Part 2).

Times are minutes since the Unix epoch. Callers remove shock-bin events and starts first.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import stats

WEEK = 7 * 24 * 60
MIN_SHIFT_WEEKS = 4
DISPERSION_ALPHA = 0.05

Times = NDArray[np.int64]


@dataclass(frozen=True)
class ShiftTest:
    n: int  # trials: upstream events x downstream series
    hits: int
    p_null: float
    p_value: float
    overdispersed: bool
    shifts: int

    @property
    def lift(self) -> float:
        return self.hits / self.n / self.p_null if self.p_null else float("inf")

    @property
    def excess_hits(self) -> float:
        return self.hits - self.n * self.p_null


def count_hits(upstream: Times, downstream: Times, window: int) -> int:
    """Upstream events with at least one downstream start within +-window (downstream sorted)."""
    first = np.searchsorted(downstream, upstream - window, side="left")
    after = np.searchsorted(downstream, upstream + window, side="right")
    return int(np.count_nonzero(after > first))


@dataclass(frozen=True)
class Counts:
    """Observed and per-shift hit counts; counts from separate groups of trials add up."""

    n: int
    hits: int
    by_shift: NDArray[np.float64]

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(self.n + other.n, self.hits + other.hits, self.by_shift + other.by_shift)


def shift_counts(
    upstream: Times,
    downstreams: Sequence[Times],
    period_start: int,
    weeks: int,
    window: int,
) -> Counts:
    """All series are shifted together, circularly, by every whole week at least 4 from zero.

    The period must be a whole number of weeks and hold every time passed in.
    """
    span = weeks * WEEK
    for series in (upstream, *downstreams):
        if series.size and not (
            series.min() >= period_start and series.max() < period_start + span
        ):
            raise ValueError("time outside the test period")
    if weeks < 2 * MIN_SHIFT_WEEKS:
        raise ValueError("period too short to shift")
    shifts = range(MIN_SHIFT_WEEKS, weeks - MIN_SHIFT_WEEKS + 1)
    observed = 0
    counts = np.zeros(len(shifts))
    for series in downstreams:
        observed += count_hits(upstream, np.sort(series), window)
        for index, k in enumerate(shifts):
            moved = np.sort((series - period_start + k * WEEK) % span + period_start)
            counts[index] += count_hits(upstream, moved, window)
    return Counts(upstream.size * len(downstreams), observed, counts)


def evaluate(total: Counts) -> ShiftTest:
    n, observed, counts = total.n, total.hits, total.by_shift
    if n == 0:
        raise ValueError("nothing to test")
    p = float(counts.mean()) / n
    if p <= 0.0 or p >= 1.0:  # no variation under the null
        return ShiftTest(n, observed, p, 1.0 if observed <= n * p else 0.0, False, counts.size)
    binomial_var = n * p * (1 - p)
    chi2 = float(((counts - n * p) ** 2).sum()) / binomial_var
    overdispersed = n > 1 and bool(stats.chi2.sf(chi2, counts.size - 1) < DISPERSION_ALPHA)
    if overdispersed:
        # method of moments: var = n p (1-p) (1 + (n-1) rho)
        rho = (float(counts.var(ddof=1)) / binomial_var - 1) / (n - 1)
        rho = min(max(rho, 1e-9), 1 - 1e-9)
        scale = (1 - rho) / rho
        p_value = float(stats.betabinom.sf(observed - 1, n, p * scale, (1 - p) * scale))
    else:
        p_value = float(stats.binom.sf(observed - 1, n, p))
    return ShiftTest(n, observed, p, p_value, overdispersed, counts.size)


def shift_test(
    upstream: Times,
    downstreams: Sequence[Times],
    period_start: int,
    weeks: int,
    window: int,
) -> ShiftTest:
    return evaluate(shift_counts(upstream, downstreams, period_start, weeks, window))
