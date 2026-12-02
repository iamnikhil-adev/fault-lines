"""Step 1.6: the G3 pooled signal test exactly as fixed in docs/preregistration.md.

Usage: python -m analysis.g3  (DATABASE_URL; writes docs/results/g3.json)
"""

import csv
import json
import os
import random
import sys
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import psycopg

from analysis.deps.events import Event, Incident, busy_bins, cluster_events, is_shock
from analysis.deps.shift_test import WEEK, Counts, evaluate, shift_counts
from collector.backfill import PILOT_OUT
from collector.load import DEFAULT_URL
from collector.probe_candidates import ROOT

OUT = ROOT / "docs" / "results" / "g3.json"
FULL_OUT = ROOT / "docs" / "results" / "g3-full.json"
SERVICES = ROOT / "data" / "services.csv"
SEED = 20261201
SAMPLE = 20
WINDOW_MIN = 60
WEEKS = 261
OPEN_CAP_MIN = 14 * 24 * 60


def minutes(moment: datetime) -> int:
    return int(moment.timestamp() // 60)


PERIOD_START = minutes(datetime(2018, 12, 31, tzinfo=UTC))
SAMPLE_FROM = minutes(datetime(2019, 1, 1, tzinfo=UTC))
SAMPLE_BEFORE = minutes(datetime(2024, 1, 1, tzinfo=UTC))


def run(
    incidents: Iterable[Incident],
    history_start: Mapping[str, int],
    upstreams: Iterable[str],
    downstreams: Iterable[str],
) -> dict[str, Any]:
    """`incidents` exclude late-posted ones (PLAN 3.4); `history_start` includes them."""
    incidents = list(incidents)
    up, down = set(upstreams), set(downstreams)
    busy = busy_bins(i for i in incidents if i.service in up)
    events = cluster_events(incidents)
    pool = [
        e
        for e in events
        if e.service in up
        and e.impact in ("major", "critical")
        and SAMPLE_FROM <= e.start < SAMPLE_BEFORE
    ]
    sample: list[Event] = (
        random.Random(SEED).sample(pool, SAMPLE) if len(pool) > SAMPLE else list(pool)
    )
    eligible = sorted(s for s in down if history_start.get(s, SAMPLE_BEFORE) < SAMPLE_FROM)
    end = PERIOD_START + WEEKS * WEEK
    starts: dict[str, list[int]] = {s: [] for s in eligible}
    for event in events:
        if event.service in starts and event.impact != "none" and PERIOD_START <= event.start < end:
            starts[event.service].append(event.start)

    total: Counts | None = None
    excluded: list[dict[str, Any]] = []
    for upstream in sorted({e.service for e in sample}):
        mine = []
        for event in (e for e in sample if e.service == upstream):
            if is_shock(event.start, busy, (upstream,)):
                excluded.append({"service": upstream, "start_min": event.start})
            else:
                mine.append(event.start)
        if not mine or not eligible:
            continue
        series = [
            np.array([t for t in starts[s] if not is_shock(t, busy, (upstream,))], dtype=np.int64)
            for s in eligible
        ]
        counts = shift_counts(
            np.array(mine, dtype=np.int64), series, PERIOD_START, WEEKS, WINDOW_MIN
        )
        total = counts if total is None else total + counts
    result: dict[str, Any] = {
        "seed": SEED,
        "window_min": WINDOW_MIN,
        "clusters_available": len(pool),
        "clusters_sampled": [{"service": e.service, "start_min": e.start} for e in sample],
        "shock_excluded": excluded,
        "downstreams": eligible,
    }
    if total is None:
        return result | {"pass": False, "reason": "no testable trials"}
    test = evaluate(total)
    return result | {
        "n": test.n,
        "hits": test.hits,
        "p_null": test.p_null,
        "p_value": test.p_value,
        "overdispersed": test.overdispersed,
        "shifts": test.shifts,
        "lift": test.lift,
        "excess_hits": test.excess_hits,
        "pass": test.p_value < 0.05,
    }


def read_database(
    connection: psycopg.Connection[Any], services: list[str]
) -> tuple[list[Incident], dict[str, int]]:
    """Incidents timed from their first post (PLAN 8.2), and each service's earliest one."""
    rows = connection.execute(
        "select i.service_slug,"
        " coalesce((select min(u.created_at) from incident_update u where u.incident_uid = i.uid),"
        "   i.created_at),"
        " i.resolved_at, i.impact, i.backfilled,"
        " array(select c.name from incident_component c where c.incident_uid = i.uid)"
        " from incident i where i.service_slug = any(%s)",
        (services,),
    ).fetchall()
    incidents: list[Incident] = []
    history_start: dict[str, int] = {}
    for service, first_post, resolved, impact, backfilled, components in rows:
        start = minutes(first_post)
        history_start[service] = min(start, history_start.get(service, start))
        if not backfilled:
            end = minutes(resolved) if resolved else start + OPEN_CAP_MIN
            incidents.append(Incident(service, start, end, impact, frozenset(components)))
    return incidents, history_start


def roles_from_csv(path: Path) -> tuple[list[str], list[str]]:
    """(upstream slugs, downstream slugs) of the final service list (step 2.1)."""
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return (
        sorted(r["slug"] for r in rows if r["role"] == "upstream"),
        sorted(r["slug"] for r in rows if r["role"] == "downstream"),
    )


def main() -> None:
    """Pilot services by default; `--full` runs the same pre-registered test on the final list."""
    if "--full" in sys.argv[1:]:
        upstreams, downstreams = roles_from_csv(SERVICES)
        out = FULL_OUT
    else:
        pilot = json.loads(PILOT_OUT.read_text(encoding="utf-8"))
        upstreams = [*pilot["upstream"], "google-cloud", "amazon-web-services"]
        downstreams, out = pilot["downstream"], OUT
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    with psycopg.connect(url) as connection:
        incidents, history_start = read_database(connection, upstreams + downstreams)
    result = run(incidents, history_start, upstreams, downstreams)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "clusters_sampled"}, indent=2))


if __name__ == "__main__":
    main()
