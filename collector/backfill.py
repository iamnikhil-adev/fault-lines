"""Fetch full incident history into data/raw/ (steps 1.4 and 2.4). Resumable.

history.json pages are re-read on every run (their numbering moves with the date); incident
files already on disk are not fetched again unless the incident was unresolved when saved.

Usage: python -m collector.backfill --pilot
"""

import argparse
import csv
import gzip
import json
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

from collector.net import Fetcher
from collector.probe_candidates import OUT as CANDIDATES
from collector.probe_candidates import ROOT
from collector.probe_history import OUT as DEPTH
from collector.probe_history import months_between

RAW = ROOT / "data" / "raw"
PILOT_OUT = ROOT / "docs" / "results" / "pilot_services.json"
PILOT_SEED = 20261201  # the seed fixed in preregistration.md
PILOT_UPSTREAMS = 30
PILOT_DOWNSTREAMS = 50
CLOUD_FEEDS = {
    "google-cloud": "https://status.cloud.google.com/incidents.json",
    "amazon-web-services": "https://history-events-us-west-2-prod.s3.amazonaws.com/historyevents.json",
}


def select_pilot(
    candidates: list[dict[str, str]], depth: list[dict[str, str]]
) -> dict[str, list[str]]:
    """Upstreams: classic Statuspage with >= 2 years (all, up to 30). Downstreams: a seeded
    sample of those whose history starts by 2018-12, as the G3 test needs."""
    earliest = {r["slug"]: r["earliest_month"] for r in depth if r["result"] == "ok"}
    months = {r["slug"]: int(r["months_history"]) for r in depth if r["result"] == "ok"}
    role = {r["slug"]: r["role"] for r in candidates if r["platform"] == "statuspage"}
    ups = sorted(s for s, r in role.items() if r == "upstream" and months.get(s, 0) >= 24)
    downs = sorted(
        s for s, r in role.items() if r == "downstream" and earliest.get(s, "9999") <= "2018-12"
    )
    rng = random.Random(PILOT_SEED)
    if len(ups) > PILOT_UPSTREAMS:
        ups = sorted(rng.sample(ups, PILOT_UPSTREAMS))
    return {
        "upstream": ups,
        "downstream": sorted(rng.sample(downs, min(PILOT_DOWNSTREAMS, len(downs)))),
    }


def save(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(gzip.compress(body, mtime=0))
    temporary.replace(path)  # a killed run never leaves a half-written file


def load_saved(path: Path) -> Any:
    return json.loads(gzip.decompress(path.read_bytes()))


def is_final(path: Path) -> bool:
    try:
        return bool(load_saved(path).get("resolved_at"))
    except (OSError, ValueError, AttributeError):
        return False


PER_HOST_WORKERS = 4  # requests in flight per host; the rate limiter still spaces them 1 s apart


def backfill_statuspage(
    fetcher: Fetcher, slug: str, url: str, pages: int, raw: Path = RAW
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "slug": slug,
        "listed": 0,
        "saved": 0,
        "present": 0,
        "failed": 0,
        "bad_pages": 0,
    }

    def listing(number: int) -> list[dict[str, Any]] | None:
        reply = fetcher.get(f"{url}/history.json?page={number}")
        try:
            return json.loads(reply.body)["months"] if reply.ok else None
        except (ValueError, KeyError, TypeError):
            return None

    def detail(code: str) -> str:
        path = raw / slug / "incidents" / f"{code}.json.gz"
        if path.exists() and is_final(path):
            return "present"
        reply = fetcher.get(f"{url}/incidents/{code}.json")
        if not reply.ok:
            return "failed"
        save(path, reply.body)
        return "saved"

    codes: dict[str, None] = {}  # ordered set
    with ThreadPoolExecutor(PER_HOST_WORKERS) as pool:
        for months in pool.map(listing, range(1, pages + 1)):
            if months is None:
                report["bad_pages"] += 1
                continue
            for month in months:
                for incident in month["incidents"]:
                    code = str(incident.get("code", ""))
                    if code.isalnum() and incident.get("impact") != "maintenance":
                        codes[code] = None
        report["listed"] = len(codes)
        for outcome in pool.map(detail, codes):
            report[outcome] += 1
    if report["bad_pages"] == pages:
        # pages moved off Statuspage keep only this API: recent incidents, with their updates
        reply = fetcher.get(f"{url}/api/v2/incidents.json")
        try:
            found = json.loads(reply.body)["incidents"] if reply.ok else None
        except (ValueError, KeyError, TypeError):
            found = None
        report["failed"] += found is None
        for incident in found or []:
            code = str(incident.get("id", ""))
            if code.isalnum() and incident.get("impact") != "maintenance":
                save(raw / slug / "incidents" / f"{code}.json.gz", json.dumps(incident).encode())
                report["listed"] += 1
                report["saved"] += 1
    print(report, flush=True)
    return report


def backfill_cloud(fetcher: Fetcher, slug: str, raw: Path = RAW) -> dict[str, Any]:
    reply = fetcher.get(CLOUD_FEEDS[slug])
    if not reply.ok:
        return {"slug": slug, "saved": 0, "failed": 1}
    body = reply.body
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    # one file per day: these feeds only hold a recent window, so older copies are kept
    save(raw / slug / f"feed-{date.today()}.json.gz", body)
    return {"slug": slug, "saved": 1, "failed": 0}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true", help="the week-1 pilot set only")
    parser.add_argument("--only", nargs="*", help="service slugs")
    args = parser.parse_args()
    candidates, depth = read_csv(CANDIDATES), read_csv(DEPTH)
    if args.pilot:
        pilot = select_pilot(candidates, depth)
        PILOT_OUT.write_text(json.dumps(pilot, indent=2) + "\n", encoding="utf-8")
        wanted = set(pilot["upstream"] + pilot["downstream"]) | set(CLOUD_FEEDS)
    elif args.only:
        wanted = set(args.only)
    else:
        # shortcut: until data/services.csv exists (step 2.1), name the services explicitly
        parser.error("use --pilot or --only")
    urls = {r["slug"]: r["status_url"] for r in candidates}
    today = date.today()
    pages = {}
    for row in depth:
        if row["earliest_month"]:
            year, month = map(int, row["earliest_month"].split("-"))
            pages[row["slug"]] = months_between((year, month), (today.year, today.month)) // 3 + 2
    fetcher = Fetcher()

    def one(slug: str) -> dict[str, Any]:
        if slug in CLOUD_FEEDS:
            return backfill_cloud(fetcher, slug)
        return backfill_statuspage(fetcher, slug, urls[slug], pages[slug])

    with ThreadPoolExecutor(32) as pool:
        reports = list(pool.map(one, sorted(wanted)))
    summary = {"finished": str(today), "http_429": fetcher.throttled, "services": reports}
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "backfill_report.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("429s", fetcher.throttled, "failed", sum(r["failed"] for r in reports))


if __name__ == "__main__":
    main()
