import numpy as np
import pytest

from analysis.deps.events import Incident, busy_bins, cluster_events, is_shock
from analysis.deps.shift_test import WEEK, count_hits, shift_test

WEEKS = 261
START = 10 * WEEK
W = 60


def incident(start: int, service: str = "a", impact: str = "minor", *parts: str) -> Incident:
    return Incident(service, start, start + 20, impact, frozenset(parts))


def test_cluster_joins_within_30_minutes_and_keeps_highest_impact() -> None:
    events = cluster_events(
        [incident(0), incident(30, impact="critical"), incident(31), incident(10, "b")]
    )
    assert [(e.service, e.start, e.impact, len(e.members)) for e in events] == [
        ("a", 0, "critical", 2),
        ("b", 10, "minor", 1),
        ("a", 31, "minor", 1),
    ]


def test_cluster_splits_on_disjoint_components_only_when_both_list_them() -> None:
    split = cluster_events([incident(0, "a", "minor", "api"), incident(5, "a", "minor", "web")])
    assert len(split) == 2
    joined = cluster_events([incident(0, "a", "minor", "api"), incident(5)])
    assert len(joined) == 1


def test_shock_needs_five_upstreams_outside_the_pair() -> None:
    busy = busy_bins([incident(5, name) for name in "abcdef"])
    assert is_shock(40, busy, pair=("a",))
    assert not is_shock(40, busy, pair=("a", "b"))
    assert not is_shock(200, busy, pair=("a",))


def test_hit_is_binary_per_upstream_event() -> None:
    up = np.array([1000, 5000], dtype=np.int64)
    down = np.array([940, 1000, 1060, 5061], dtype=np.int64)
    assert count_hits(up, down, W) == 1


def random_times(rng: np.random.Generator, count: int) -> np.ndarray:
    return np.sort(rng.integers(START, START + WEEKS * WEEK, count))


def test_planted_dependency_is_recovered() -> None:
    rng = np.random.default_rng(1)
    up = random_times(rng, 60)
    caused = up[:30] + rng.integers(0, 30, 30)
    down = np.sort(np.concatenate([caused, random_times(rng, 150)]))
    down = np.clip(down, START, START + WEEKS * WEEK - 1)
    result = shift_test(up, [down], START, WEEKS, W)
    assert result.p_value < 1e-6
    assert result.hits >= 30 and result.lift > 5


@pytest.mark.parametrize("downstreams", [1, 20])
def test_independent_series_rarely_pass(downstreams: int) -> None:
    rng = np.random.default_rng(2)
    runs = 400 if downstreams == 1 else 200
    events = 100 if downstreams == 1 else 20
    passed = 0
    for _ in range(runs):
        series = [random_times(rng, 200) for _ in range(downstreams)]
        result = shift_test(random_times(rng, events), series, START, WEEKS, W)
        passed += result.p_value < 0.05
    # about 5% or fewer: a discrete test is conservative
    assert 0.005 <= passed / runs <= 0.085


def test_times_outside_the_period_are_rejected() -> None:
    with pytest.raises(ValueError):
        shift_test(np.array([0]), [np.array([START])], START, WEEKS, W)
