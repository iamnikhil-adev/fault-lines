"""Step 1.2 (G1): earliest month with an incident for each Statuspage service.

history.json pages hold 3 months each, page 1 the newest. Walking every page is wasteful, so
start at the page covering the status page's creation date, walk older until EMPTY_STOP pages
in a row hold no incident, and walk newer only if nothing was found.

Usage: python -m collector.probe_history
"""

import csv
import json
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from collector.net import Fetcher
from collector.probe_candidates import OUT as CANDIDATES
from collector.probe_candidates import ROOT, write_csv

OUT = ROOT / "data" / "history_depth.csv"
EMPTY_STOP = 4  # shortcut: a quiet gap longer than a year hides older incidents (understates depth)
MAX_PAGE = 80
MONTHS = "January February March April May June July August September October November December"
FIELDS = ["slug", "role", "page_created", "earliest_month", "months_history", "pages", "result"]

Month = tuple[int, int]  # (year, month)
PageFetch = Callable[[int], dict[str, object] | None]


def months_between(older: Month, newer: Month) -> int:
    return (newer[0] - older[0]) * 12 + newer[1] - older[1]


def incident_months(page: dict[str, object]) -> list[Month]:
    names = MONTHS.split()
    months = page["months"]
    assert isinstance(months, list)
    return [(m["year"], names.index(m["name"]) + 1) for m in months if m["incidents"]]


def earliest_incident(fetch: PageFetch, today: date) -> tuple[Month | None, str, int, str]:
    """Returns (earliest month, page creation date, pages fetched, ok|no_incidents|error)."""
    cache: dict[int, dict[str, object] | None] = {}

    def get(number: int) -> dict[str, object] | None:
        if number not in cache:
            cache[number] = fetch(number)
        return cache[number]

    first = get(1)
    if first is None:
        return None, "", len(cache), "error"
    status = first.get("page_status")
    page = status.get("page", {}) if isinstance(status, dict) else {}
    created = str(page.get("created_at") or "")[:10]
    start = 1
    if created:
        then = date.fromisoformat(created)
        start = months_between((then.year, then.month), (today.year, today.month)) // 3 + 1
        start = max(1, min(start, MAX_PAGE))
    found: list[Month] = []
    empty, number = 0, start
    while empty < EMPTY_STOP and number <= MAX_PAGE:
        current = get(number)
        if current is None:
            return None, created, len(cache), "error"
        months = incident_months(current)
        found += months
        empty = 0 if months else empty + 1
        number += 1
    number = start - 1
    while not found and number >= 1:
        current = get(number)
        if current is None:
            return None, created, len(cache), "error"
        found = incident_months(current)
        number -= 1
    if not found:
        return None, created, len(cache), "no_incidents"
    return min(found), created, len(cache), "ok"


def probe(fetcher: Fetcher, row: dict[str, str], today: date) -> dict[str, str]:
    def fetch(number: int) -> dict[str, object] | None:
        reply = fetcher.get(f"{row['status_url']}/history.json?page={number}")
        if not reply.ok:
            return None
        try:
            data = json.loads(reply.body)
        except ValueError:
            return None
        return data if isinstance(data, dict) and isinstance(data.get("months"), list) else None

    month, created, pages, result = earliest_incident(fetch, today)
    return {
        "slug": row["slug"],
        "role": row["role"],
        "page_created": created,
        "earliest_month": f"{month[0]}-{month[1]:02d}" if month else "",
        "months_history": str(months_between(month, (today.year, today.month))) if month else "",
        "pages": str(pages),
        "result": result,
    }


def main() -> None:
    fetcher = Fetcher()
    today = date.today()
    with CANDIDATES.open(encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["platform"] == "statuspage"]
    with ThreadPoolExecutor(32) as pool:
        results = list(pool.map(lambda row: probe(fetcher, row, today), rows))
    write_csv(OUT, results, FIELDS)
    print(f"as of {today}: {len(rows)} Statuspage services, 429s {fetcher.throttled}")
    print("results:", Counter(r["result"] for r in results))
    for years in (2, 1):
        deep = [r for r in results if int(r["months_history"] or -1) >= 12 * years]
        print(f">= {years} years: {len(deep)} {dict(Counter(r['role'] for r in deep))}")


if __name__ == "__main__":
    main()
