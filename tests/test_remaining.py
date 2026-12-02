import numpy as np
import pytest

from analysis.bins import EDGES, N_BINS, bin_of
from analysis.remaining import lognormal_remaining, remaining_quantiles


def exponential(mean_minutes: float) -> np.ndarray:
    return np.exp(-EDGES[1:] / mean_minutes)


def test_bins_cover_five_minutes_to_fourteen_days() -> None:
    assert len(EDGES) == N_BINS + 1
    assert EDGES[0] == pytest.approx(5) and EDGES[-1] == pytest.approx(14 * 24 * 60)
    assert list(bin_of(np.array([1.0, 5.0, 1e9]))) == [0, 0, N_BINS - 1]


def test_a_memoryless_incident_has_the_same_remaining_time_however_long_it_has_run() -> None:
    survival = exponential(60.0)
    for elapsed in (0.0, 30.0, 120.0):
        q10, q50, q90 = remaining_quantiles(survival, elapsed) or (0, 0, 0)
        assert q50 == pytest.approx(60 * np.log(2), rel=0.12)
        assert q90 == pytest.approx(60 * np.log(10), rel=0.12)
        assert 0 < q10 < q50 < q90


def test_a_heavy_tailed_incident_gets_longer_the_longer_it_has_run() -> None:
    survival = (EDGES[1:] / EDGES[0]) ** -0.8  # power law: old incidents stay old
    short = remaining_quantiles(survival, 10.0)
    long = remaining_quantiles(survival, 600.0)
    assert short is not None and long is not None and long[1] > 5 * short[1]


def test_mass_beyond_the_last_edge_runs_to_the_cap() -> None:
    survival = np.full(N_BINS, 0.8)  # 80% last past 14 days
    q = remaining_quantiles(survival, 100.0)
    assert q is not None and q[2] == pytest.approx(EDGES[-1] - 100.0, rel=1e-6)


def test_it_stays_silent_when_the_curve_has_nothing_to_say() -> None:
    assert remaining_quantiles(exponential(60.0), EDGES[-1] + 1) is None  # past the cap
    assert remaining_quantiles(np.zeros(N_BINS), 60.0) is None  # no chance of lasting this long


def test_the_lognormal_remaining_time_starts_at_the_plain_quantiles_and_grows_with_age() -> None:
    from statistics import NormalDist

    margin, sigma = np.log(60.0), 1.0
    fresh = lognormal_remaining(margin, sigma, 1e-6)
    assert fresh is not None
    assert fresh[1] == pytest.approx(60.0, rel=1e-3)  # the median of the whole duration
    assert fresh[2] == pytest.approx(60.0 * np.exp(NormalDist().inv_cdf(0.9)), rel=1e-3)
    older = lognormal_remaining(margin, sigma, 240.0)
    assert older is not None and older[1] > fresh[1]  # a heavy tail: the longer, the longer
    assert 0 < older[0] < older[1] < older[2] <= EDGES[-1]


def test_the_lognormal_stays_silent_when_the_model_gives_no_chance() -> None:
    assert lognormal_remaining(np.log(1.0), 0.1, 1e6) is None
