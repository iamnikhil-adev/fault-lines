"""Step 4.1 real run: cluster the loaded incidents into events and list the shock bins.

Reads the VM database through the same reader as G3 and the final service list; writes
docs/results/events.json. A shock bin is an hour with at least 5 distinct upstreams in incident.
Usage: make events
"""

import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from analysis.deps.events import SHOCK_UPSTREAMS, busy_bins, cluster_events
from analysis.g3 import read_database, roles_from_csv

OUT = Path("docs/results/events.json")


def main() -> None:
    upstream, downstream = roles_from_csv(Path("data/services.csv"))
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        incidents, _ = read_database(connection, upstream + downstream)
    events = cluster_events(incidents)
    up = set(upstream)
    busy = busy_bins([i for i in incidents if i.service in up])
    shock = sorted(b for b, services in busy.items() if len(services) >= SHOCK_UPSTREAMS)
    per_year = Counter(datetime.fromtimestamp(b * 3600, UTC).year for b in shock)
    result = {
        "incidents": len(incidents),
        "events": len(events),
        "events_per_incident": round(len(events) / max(1, len(incidents)), 3),
        "upstreams": len(upstream),
        "downstreams": len(downstream),
        "shock_bins": len(shock),
        "shock_bins_by_year": dict(sorted(per_year.items())),
        "busiest_bins": [
            {"hour_since_epoch": b, "upstreams_in_incident": len(busy[b])}
            for b in sorted(shock, key=lambda b: -len(busy[b]))[:10]
        ],
    }
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
