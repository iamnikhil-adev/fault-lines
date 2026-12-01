"""PLAN 20: which fields do Statuspage incident records have (is there a backfill flag)?

Takes one old incident from each of 20 services (history page 5, about a year back).
Usage: python -m collector.probe_fields  (writes docs/results/statuspage_fields.json)
"""

import csv
import json

from collector.net import Fetcher
from collector.probe_candidates import OUT as CANDIDATES
from collector.probe_candidates import ROOT

OUT = ROOT / "docs" / "results" / "statuspage_fields.json"
SAMPLE = 20


def main() -> None:
    fetcher = Fetcher()
    with CANDIDATES.open(encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["platform"] == "statuspage"]
    incident_keys: set[str] = set()
    update_keys: set[str] = set()
    sampled: list[str] = []
    for row in rows:
        if len(sampled) == SAMPLE:
            break
        page = fetcher.get(f"{row['status_url']}/history.json?page=5")
        if not page.ok:
            continue
        codes = [i["code"] for m in json.loads(page.body)["months"] for i in m["incidents"]]
        if not codes:
            continue
        reply = fetcher.get(f"{row['status_url']}/incidents/{codes[0]}.json")
        if not reply.ok:
            continue
        incident = json.loads(reply.body)
        incident_keys |= set(incident)
        update_keys |= {key for u in incident.get("incident_updates", []) for key in u}
        sampled.append(f"{row['slug']}/{codes[0]}")
    result = {
        "sampled": sampled,
        "incident_keys": sorted(incident_keys),
        "update_keys": sorted(update_keys),
        "backfill_like_keys": sorted(k for k in incident_keys | update_keys if "backfill" in k),
    }
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(len(sampled), "sampled; backfill-like keys:", result["backfill_like_keys"])


if __name__ == "__main__":
    main()
