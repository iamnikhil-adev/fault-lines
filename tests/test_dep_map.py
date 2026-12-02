import numpy as np

from analysis.deps.pairs import (
    MIN_EVENTS,
    auc_of_stated,
    benjamini_hochberg,
    calibration,
    choose_window,
    run_pairs,
)
from analysis.deps.shift_test import WEEK

WEEKS = 60
SPAN = WEEKS * WEEK


def world(seed: int, n_null: int = 6) -> dict[str, list[int]]:
    """U, a downstream D that follows 80% of U's events 10 minutes later, and null downstreams."""
    rng = np.random.default_rng(seed)
    up = sorted(int(t) for t in rng.integers(0, SPAN - 60, 30))
    follow = [t + 10 for t in up if rng.random() < 0.8]
    out = {"U": up, "D": sorted(follow + [int(t) for t in rng.integers(0, SPAN, 20)])}
    for i in range(n_null):
        out[f"N{i}"] = sorted(int(t) for t in rng.integers(0, SPAN, 45))
    return out


def test_a_planted_dependency_is_found_and_nulls_are_not() -> None:
    starts = world(1)
    downs = [s for s in starts if s != "U"]
    pairs = run_pairs(starts, ["U"], downs, {}, 0, WEEKS, 30)
    by = {p.downstream: p for p in pairs}
    assert by["D"].p_value < 1e-9 and by["D"].hits >= 20 and by["D"].lift > 5
    assert all(p.p_value > 0.01 for d, p in by.items() if d != "D")
    rejected = dict(zip(by, benjamini_hochberg([p.p_value for p in by.values()]), strict=True))
    assert rejected["D"] and not any(r for d, r in rejected.items() if d != "D")


def test_pairs_need_five_events_on_each_side() -> None:
    starts = {"U": list(range(0, 4 * WEEK, WEEK // 2)), "few": [10, 20, 30, 40], "ok": [5] * 5}
    pairs = run_pairs(starts, ["U"], ["few", "ok"], {}, 0, WEEKS, 30)
    assert [p.downstream for p in pairs] == ["ok"] and MIN_EVENTS == 5
    assert run_pairs(starts, ["ok"], ["U"], {}, 0, WEEKS, 30)[0].n_u == 5


def test_events_inside_shock_hours_are_removed() -> None:
    starts = world(2)
    others = {"X1", "X2", "X3", "X4", "X5"}
    busy = {t // 60: set(others) for t in starts["U"]}  # every upstream event is in a shock hour
    assert run_pairs(starts, ["U"], ["D"], busy, 0, WEEKS, 30) == []


def test_benjamini_hochberg_on_a_known_vector() -> None:
    p = [0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, 0.212, 0.216]
    assert benjamini_hochberg(p) == [True, True] + [False] * 8
    assert benjamini_hochberg([0.9, 0.8]) == [False, False]
    assert benjamini_hochberg([0.04, 0.001, 0.03]) == [True, True, True]


def test_auc_is_one_when_stated_pairs_rank_first_and_none_without_a_label() -> None:
    starts = world(3)
    pairs = run_pairs(starts, ["U"], [s for s in starts if s != "U"], {}, 0, WEEKS, 30)
    assert auc_of_stated(pairs, {("U", "D")}) == 1.0
    ranked_last = [p for p in pairs if p.downstream != "D"]
    assert auc_of_stated(ranked_last, {("U", "D")}) is None
    worst = max(pairs, key=lambda p: p.p_value)  # ties at p = 1 count half, so not exactly 0
    assert 0.0 <= (auc_of_stated(pairs, {("U", worst.downstream)}) or 1.0) <= 0.25


def test_window_choice_takes_the_best_auc_and_the_narrower_one_on_a_tie() -> None:
    starts = world(4)
    downs = [s for s in starts if s != "U"]
    best, aucs = choose_window(starts, ["U"], downs, {}, 0, WEEKS, {("U", "D")})
    assert set(aucs) == {15, 30, 60} and all(a == 1.0 for a in aucs.values()) and best == 15
    assert choose_window(starts, ["U"], downs, {}, 0, WEEKS, set()) == (
        None,
        {15: None, 30: None, 60: None},
    )


def test_calibration_destroys_the_planted_dependency() -> None:
    starts = world(5, n_null=8)
    downs = [s for s in starts if s != "U"]
    real = run_pairs(starts, ["U"], downs, {}, 0, WEEKS, 30)
    assert min(p.p_value for p in real) < 1e-9
    result = calibration(starts, ["U"], downs, {}, 0, WEEKS, 30, seed=7)
    assert result["m"] == len(real) and result["rejected"] == 0
