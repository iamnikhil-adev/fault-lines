from datetime import date

from collector.probe_history import MONTHS, PageFetch, earliest_incident, months_between

TODAY = date(2026, 12, 1)


def fake(created: str, incident_months: set[tuple[int, int]], broken: int = 0) -> PageFetch:
    def fetch(page: int) -> dict[str, object] | None:
        if page == broken:
            return None
        months = []
        for back in range(3 * (page - 1), 3 * page):
            index = TODAY.year * 12 + TODAY.month - 1 - back
            year, month = divmod(index, 12)
            hit = (year, month + 1) in incident_months
            months.append(
                {"year": year, "name": MONTHS.split()[month], "incidents": [1] if hit else []}
            )
        return {"months": months, "page_status": {"page": {"created_at": created}}}

    return fetch


def test_finds_incident_backfilled_before_page_creation() -> None:
    month, _, pages, result = earliest_incident(
        fake("2020-06-01T00:00:00Z", {(2019, 9), (2025, 1)}), TODAY
    )
    assert (month, result) == ((2019, 9), "ok")
    assert pages < 12


def test_walks_newer_when_nothing_at_or_before_creation() -> None:
    month, _, _, result = earliest_incident(fake("2018-01-01", {(2024, 5), (2026, 2)}), TODAY)
    assert (month, result) == ((2024, 5), "ok")


def test_no_incidents_and_errors_are_reported_not_guessed() -> None:
    assert earliest_incident(fake("2025-01-01", set()), TODAY)[3] == "no_incidents"
    assert earliest_incident(fake("2020-01-01", {(2025, 1)}, broken=29), TODAY)[3] == "error"


def test_months_between() -> None:
    assert months_between((2024, 12), (2026, 12)) == 24
