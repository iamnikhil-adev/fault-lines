"""Steps 1.2/1.3 (G1): depth of the Google Cloud and AWS public incident histories.

Also records the two PLAN 20 checks on a Statuspage-compatible host whose robots.txt allows
/api/. Usage: python -m collector.probe_cloud  (writes docs/results/cloud_depth.json)
"""

import gzip
import json
import re
from datetime import UTC, date, datetime

from collector.net import Fetcher
from collector.probe_candidates import ROOT

OUT = ROOT / "docs" / "results" / "cloud_depth.json"
GCP = "https://status.cloud.google.com"
AWS = "https://history-events-us-west-2-prod.s3.amazonaws.com/historyevents.json"
COMPATIBLE_SAMPLE = "https://status.openai.com/api/v2/incidents.json"
DATE = re.compile(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (20\d\d)\b")


def page_dates(html: str) -> list[date]:
    return [datetime.strptime(" ".join(m), "%d %b %Y").date() for m in DATE.findall(html)]


def gcp_depth(fetcher: Fetcher) -> dict[str, object]:
    feed = json.loads(fetcher.get(f"{GCP}/incidents.json").body)
    products = json.loads(fetcher.get(f"{GCP}/products.json").body)["products"]
    dates: list[date] = []
    incidents: set[str] = set()
    failed = 0
    for product in products:
        reply = fetcher.get(f"{GCP}/products/{product['id']}/history")
        if not reply.ok:
            failed += 1
            continue
        html = reply.body.decode("utf-8", "replace")
        dates += page_dates(html)
        incidents |= set(re.findall(r'href="[^"]*incidents/([A-Za-z0-9]+)"', html))
    return {
        "incidents_json": {
            "count": len(feed),
            "earliest": min(i["begin"] for i in feed)[:10],
            "latest": max(i["begin"] for i in feed)[:10],
        },
        "product_history_pages": {
            "products": len(products),
            "failed": failed,
            "distinct_incident_links": len(incidents),
            "earliest": str(min(dates)) if dates else None,
        },
    }


def aws_depth(fetcher: Fetcher) -> dict[str, object]:
    reply = fetcher.get(AWS)
    raw = gzip.decompress(reply.body) if reply.body[:2] == b"\x1f\x8b" else reply.body
    feed = json.loads(raw.decode("utf-8-sig"))
    times = [int(event["date"]) for events in feed.values() for event in events]
    return {
        "source": AWS,
        "events": len(times),
        "earliest": str(datetime.fromtimestamp(min(times), UTC).date()),
        "latest": str(datetime.fromtimestamp(max(times), UTC).date()),
    }


def compatible_sample(fetcher: Fetcher) -> dict[str, object]:
    reply = fetcher.get(COMPATIBLE_SAMPLE)
    if not reply.ok:
        return {"url": COMPATIBLE_SAMPLE, "status": reply.status}
    incidents = json.loads(reply.body)["incidents"]
    return {
        "url": COMPATIBLE_SAMPLE,
        "incidents": len(incidents),
        "with_embedded_updates": sum(bool(i.get("incident_updates")) for i in incidents),
        "incident_keys": sorted({key for i in incidents for key in i}),
    }


def main() -> None:
    fetcher = Fetcher()
    result = {
        "probed_on": str(date.today()),
        "gcp": gcp_depth(fetcher),
        "aws": aws_depth(fetcher),
        "statuspage_compatible_sample": compatible_sample(fetcher),
        "http_429": fetcher.throttled,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
