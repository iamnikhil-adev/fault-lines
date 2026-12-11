from datetime import UTC, datetime

from analysis.assistant_data import SNIPPET, entries


def test_index_entries_are_short_and_carry_no_personal_data() -> None:
    day = datetime(2026, 12, 1, tzinfo=UTC)
    first = "Contact jane@example.com. " + "x" * 400
    [one] = entries([("svc", day, "Outage", first, "Fixed, says engineer Jane Doe")])
    assert one["d"] == "2026-12-01"
    assert "jane@example.com" not in one["first"] and len(one["first"]) == SNIPPET
    assert "Jane Doe" not in one["last"]
    # a one-update incident is not repeated
    assert "last" not in entries([("svc", day, "Outage", "same", "same")])[0]
