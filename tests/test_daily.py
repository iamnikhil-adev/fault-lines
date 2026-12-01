from datetime import UTC, datetime, timedelta

from analysis.daily import freshness

NOW = datetime(2026, 12, 1, tzinfo=UTC)


def runs_every(minutes: int, days: float = 30) -> list[datetime]:
    count = int(days * 24 * 60 / minutes)
    return [NOW - timedelta(minutes=minutes * i) for i in range(count)]


def test_runs_every_30_minutes_meet_the_slo() -> None:
    result = freshness(runs_every(30), NOW)
    assert result["status"] == "ok" and result["p95_minutes"] < 30


def test_runs_every_3_hours_breach_it() -> None:
    result = freshness(runs_every(180), NOW)
    assert result["status"] == "breach" and result["p95_minutes"] > 60


def test_a_long_outage_in_the_window_breaches_it() -> None:
    gap = [r for r in runs_every(30) if not NOW - timedelta(days=10) < r < NOW - timedelta(days=7)]
    assert freshness(gap, NOW)["status"] == "breach"


def test_no_recent_runs_means_no_data_not_a_breach() -> None:
    assert freshness([], NOW)["status"] == "no_data"
    assert freshness([NOW - timedelta(days=45)], NOW)["status"] == "no_data"
