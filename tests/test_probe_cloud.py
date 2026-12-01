from datetime import date

from collector.probe_cloud import page_dates


def test_page_dates_reads_history_table_dates() -> None:
    html = "<td>8 Jan 2022</td><td>19 Oct 2026</td> version 2021 3 hours"
    assert page_dates(html) == [date(2022, 1, 8), date(2026, 10, 19)]
