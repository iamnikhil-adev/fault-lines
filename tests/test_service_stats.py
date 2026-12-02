from datetime import UTC, datetime, timedelta

from analysis.service_stats import WINDOW, compute

NOW = datetime(2026, 12, 1, tzinfo=UTC)


def at(window: int, n: int = 1) -> list[datetime]:
    """n incidents in the middle of the 30-day window `window` back (0 = the current one)."""
    return [NOW - WINDOW * window - timedelta(days=15, hours=i) for i in range(n)]


Row = tuple[str, datetime, str, bool]


def rows(
    service: str, times: list[datetime], impact: str = "minor", late: bool = False
) -> list[Row]:
    return [(service, t, impact, late) for t in times]


def history(per_window: list[int]) -> list[datetime]:
    return [t for w, n in enumerate(per_window, start=1) for t in at(w, n)]


def test_a_service_far_above_its_own_baseline_is_unusual() -> None:
    quiet_year = history([1, 2, 1, 1, 2, 1, 1, 2, 1, 1, 2, 1])
    stats = compute(rows("a", quiet_year + at(0, 9)), NOW)["a"]
    assert stats["current_30d"] == 9 and stats["unusual"] is True
    assert stats["baseline"]["mean_30d"] == 1.333 and stats["baseline"]["ratio"] == 6.75


def test_a_noisy_service_is_not_blamed_for_being_noisy() -> None:
    noisy_year = history([8, 14, 6, 15, 9, 12, 7, 16, 10, 13, 5, 14])
    assert compute(rows("n", noisy_year + at(0, 15)), NOW)["n"]["unusual"] is False


def test_fewer_than_three_incidents_is_never_unusual() -> None:
    year = history([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1])
    assert compute(rows("s", year + at(0, 2)), NOW)["s"]["unusual"] is False


def test_a_short_history_has_no_baseline() -> None:
    stats = compute(rows("new", history([3, 3, 3]) + at(0, 8)), NOW)["new"]
    assert stats["baseline"] is None and stats["unusual"] is False and stats["current_30d"] == 8


def test_late_posted_and_no_impact_incidents_are_left_out() -> None:
    mixed = rows("m", at(0, 5), late=True) + rows("m", at(0, 5), impact="none")
    assert compute(mixed + rows("m", at(0, 1)), NOW)["m"]["current_30d"] == 1
    assert "gone" not in compute(rows("gone", at(0, 3), late=True), NOW)
