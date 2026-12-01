from datetime import UTC, datetime

import numpy as np
import pytest

from analysis.dataset import Row
from analysis.metrics import (
    censoring_rate,
    concordance,
    coverage_80,
    kaplan_meier_at,
    median_abs_log_error,
    predict_median,
    provider_median,
    split,
)


def row(service: str, year: int, minutes: float, event: bool = True) -> Row:
    posted = datetime(year, 6, 1, tzinfo=UTC)
    return Row(f"{service}{year}{minutes}", service, posted, {}, minutes, event)


def test_split_by_year_with_boundaries() -> None:
    rows = [row("a", 2023, 1), row("a", 2024, 1), row("a", 2025, 1), row("a", 2026, 1)]
    assert [len(part) for part in split(rows)] == [1, 1, 2]


def test_provider_median_uses_observed_rows_and_falls_back_to_global() -> None:
    train = [
        row("a", 2022, 10),
        row("a", 2022, 30),
        row("a", 2022, 99999, event=False),
        row("b", 2022, 50),
    ]
    model = provider_median(train)
    assert model["a"] == 20 and model["b"] == 50
    assert list(predict_median(model, [row("a", 2025, 1), row("new", 2025, 1)])) == [20, 30]


def test_concordance_perfect_reversed_ties_and_censoring() -> None:
    m, e = np.array([1.0, 2.0, 3.0]), np.array([True, True, True])
    assert concordance(m, e, np.array([1.0, 2.0, 3.0])) == 1.0
    assert concordance(m, e, np.array([3.0, 2.0, 1.0])) == 0.0
    assert concordance(m, e, np.ones(3)) == 0.5
    # with no observed events there is no comparable pair
    assert np.isnan(concordance(m, np.array([False, False, False]), np.ones(3)))


def test_median_abs_log_error_ignores_censored_rows() -> None:
    m, e = np.array([9.0, 99.0, 1e6]), np.array([True, True, False])
    assert median_abs_log_error(m, e, np.array([9.0, 99.0, 1.0])) == 0.0


def test_kaplan_meier_equals_the_plain_share_without_censoring() -> None:
    m = np.array([1.0, 2.0, 3.0, 4.0])
    assert kaplan_meier_at(m, np.ones(4, dtype=bool), 2.0) == pytest.approx(0.5)
    # a row censored at 1 leaves 3 at risk at t=2, so P(T<=2) = 1/3
    assert kaplan_meier_at(m, np.array([False, True, True, True]), 2.0) == pytest.approx(1 / 3)


def test_coverage_is_one_for_a_very_wide_interval() -> None:
    rng = np.random.default_rng(0)
    m = rng.exponential(60, 200) + 1
    out = coverage_80(m, np.ones(200, dtype=bool), np.full(200, 0.01), np.full(200, 1e9))
    assert all(b["coverage"] == pytest.approx(1.0) for b in out)


def test_censoring_rate() -> None:
    assert censoring_rate([row("a", 2025, 1), row("a", 2025, 2, event=False)]) == 0.5
