"""Google Cloud history from the public incident pages (step 2.4, PLAN 7).

`incidents.json` holds only the latest incidents; each product's history page links older ones
back to 2021. This reads those pages in two stages: `fetch` saves each incident page (gzip) under
data/raw/google-cloud/html/, `build` parses the saved pages into entries shaped like
`incidents.json` so the existing `gcp` adapter loads them unchanged
(data/raw/google-cloud/feed-0-html.json.gz sorts before the real feeds, which therefore win).

The page has no severity field: it is taken from the worst status icon among the updates
(information = low, disruption = medium, outage = high). That is a derived value, logged in
docs/deviations.md.

Usage: python -m collector.gcp_html fetch | build
"""

import gzip
import html
import json
import re
import sys
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from collector.backfill import RAW, save
from collector.net import Fetcher

BASE = "https://status.cloud.google.com"
FOLDER = RAW / "google-cloud"
PAGES = FOLDER / "html"
OUT = FOLDER / "feed-0-html.json.gz"
PACIFIC = ZoneInfo("America/Los_Angeles")
UTC = ZoneInfo("UTC")
STATUS = {
    "information": "SERVICE_INFORMATION",
    "disruption": "SERVICE_DISRUPTION",
    "outage": "SERVICE_OUTAGE",
    "available": "AVAILABLE",
}
SEVERITY = {"SERVICE_INFORMATION": "low", "SERVICE_DISRUPTION": "medium", "SERVICE_OUTAGE": "high"}
RANK = list(SEVERITY)


def incident_ids(page: str) -> set[str]:
    return set(re.findall(r'href="[^"]*incidents/([A-Za-z0-9]+)"', page))


def _text(fragment: str) -> str:
    fragment = re.sub(r"</(p|li|h\d|tr)>|<br\s*/?>", "\n", fragment)
    fragment = re.sub(r"<li[^>]*>", "- ", fragment)
    plain = html.unescape(re.sub(r"<[^>]+>", "", fragment))
    return re.sub(r"\n{3,}", "\n\n", plain).strip()


def _utc(local: datetime) -> str:
    return local.replace(tzinfo=PACIFIC).astimezone(UTC).isoformat()


def parse_incident(incident_id: str, page: str) -> dict[str, Any] | None:
    """One incident page as an `incidents.json` entry, or None for a merged or empty page."""
    title = re.search(r'<h2 class="incident-description">(.*?)</h2>', page, re.S)
    start = re.search(r'class="start-time">([^<]+)<', page)
    end = re.search(r'class="end-time">([^<]+)<', page)
    table = re.search(r'<table class="status-updates.*?<tbody>(.*?)</tbody>', page, re.S)
    if not (title and start and table) or "is being merged with an existing incident" in page:
        return None  # a merged page repeats another incident, which is kept
    updates: list[dict[str, str]] = []
    for row in re.findall(r"<tr>(.*?)</tr>", table.group(1), re.S):
        icon = re.search(r"psd__(available|information|disruption|outage)", row)
        date = re.search(r'<th class="date"[^>]*>([^<]+)<', row)
        clock = re.search(r'<td class="time">(\d\d:\d\d) P[SD]T<', row)
        body = re.search(r'<td class="description">(.*?)</td>', row, re.S)
        if not (icon and date and clock and body):
            continue
        stamp = f"{date.group(1).strip()} {clock.group(1)}"
        when = _utc(datetime.strptime(stamp, "%d %b %Y %H:%M"))
        updates.append(
            {
                "created": when,
                "modified": when,
                "when": when,
                "text": _text(body.group(1)),
                "status": STATUS[icon.group(1)],
            }
        )
    if not updates:
        return None
    seen = [u["status"] for u in updates if u["status"] in SEVERITY]
    worst = max(seen, key=RANK.index, default="SERVICE_INFORMATION")
    return {
        "id": incident_id,
        "begin": _utc(datetime.strptime(start.group(1).strip(), "%Y-%m-%d %H:%M")),
        "created": min(u["created"] for u in updates),
        "end": _utc(datetime.strptime(end.group(1).strip(), "%Y-%m-%d %H:%M")) if end else None,
        "external_desc": _text(title.group(1)),
        "severity": SEVERITY[worst],
        "status_impact": worst,
        "updates": updates,
    }


def fetch() -> None:
    fetcher = Fetcher()
    known: set[str] = set()
    for path in FOLDER.glob("feed-2*.json.gz"):
        known |= {i["id"] for i in json.loads(gzip.decompress(path.read_bytes()))}
    products = json.loads(fetcher.get(f"{BASE}/products.json").body)["products"]
    ids: set[str] = set()
    for product in products:
        reply = fetcher.get(f"{BASE}/products/{product['id']}/history")
        if reply.ok:
            ids |= incident_ids(reply.body.decode("utf-8", "replace"))
    todo = sorted(ids - known)
    print(len(ids), "linked,", len(todo), "not in the JSON feed", flush=True)
    for n, incident_id in enumerate(todo, 1):
        target = PAGES / f"{incident_id}.html.gz"
        if not target.exists():
            reply = fetcher.get(f"{BASE}/incidents/{incident_id}")
            if reply.ok:
                save(target, reply.body)
        if n % 50 == 0:
            print(n, "of", len(todo), flush=True)


def build() -> None:
    entries, skipped = [], 0
    for path in sorted(PAGES.glob("*.html.gz")):
        page = gzip.decompress(path.read_bytes()).decode("utf-8", "replace")
        parsed = parse_incident(path.name.removesuffix(".html.gz"), page)
        if parsed:
            entries.append(parsed)
        else:
            skipped += 1
    OUT.write_bytes(gzip.compress(json.dumps(entries).encode()))
    print(len(entries), "incidents parsed,", skipped, "pages skipped (merged or empty)")


if __name__ == "__main__":
    {"fetch": fetch, "build": build}[sys.argv[1] if len(sys.argv) > 1 else "build"]()
