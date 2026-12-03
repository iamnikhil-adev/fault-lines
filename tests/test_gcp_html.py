from pathlib import Path

from collector.gcp_html import incident_ids, parse_incident
from collector.normalise import gcp

PAGE = (Path(__file__).parent.parent / "collector/fixtures/gcp_incident_page.html").read_text(
    encoding="utf-8"
)


def test_parse_converts_pacific_times_to_utc() -> None:
    entry = parse_incident("abc", PAGE)
    assert entry is not None
    assert entry["begin"] == "2022-05-09T06:24:00+00:00"  # 23:24 PDT on the 8th
    assert entry["end"] == "2022-05-09T09:42:00+00:00"
    assert entry["created"] == "2022-05-09T08:28:00+00:00"  # the first update
    assert entry["severity"] == "medium" and len(entry["updates"]) == 4


def test_adapter_loads_the_parsed_entry() -> None:
    entry = parse_incident("abc", PAGE)
    result = gcp("google-cloud", [entry])
    assert len(result.incidents) == 1 and not result.quarantine
    assert result.incidents[0]["impact"] == "major"


def test_merged_page_is_skipped_and_ids_are_read() -> None:
    merged = PAGE.replace("Incident affecting", "is being merged with an existing incident")
    assert parse_incident("abc", merged) is None
    assert incident_ids('<a href="/incidents/Ab1">x</a> <a href="incidents/Ab1">') == {"Ab1"}
