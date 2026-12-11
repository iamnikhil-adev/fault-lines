"""Daily publication job (PLAN 5, 11.5): public derived snapshot and the freshness SLO.

Reads Neon with the read-only role. The snapshot holds natural keys, timestamps, impact and
hashes, never update text. Usage: python -m analysis.daily OUT_DIR   (NEON_READONLY_URL)
Writes snapshot.json.gz, snapshot.sha256, slo.json and search-index.json (short excerpts, the
one file with text) into OUT_DIR.
"""

import gzip
import hashlib
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import psycopg

from analysis import service_stats
from analysis.assistant_data import ROWS, entries
from analysis.research_snapshot import REVIEWS
from analysis.services_final import cleared_slugs

SLO_MINUTES = 60
WINDOW_DAYS = 30
STEP_MINUTES = 5


def freshness(finishes: list[datetime], now: datetime) -> dict[str, Any]:
    """Age of the newest completed run, sampled every 5 minutes over the last 30 days."""
    start = now - timedelta(days=WINDOW_DAYS)
    runs = sorted(f for f in finishes if f <= now)
    if not runs or runs[-1] < start:
        return {"status": "no_data", "slo_minutes": SLO_MINUTES}
    ticks = [start + timedelta(minutes=STEP_MINUTES * i) for i in range(WINDOW_DAYS * 288 + 1)]
    seen = np.searchsorted(
        np.array([r.timestamp() for r in runs]), [t.timestamp() for t in ticks], side="right"
    )
    ages = [
        (tick - runs[i - 1]).total_seconds() / 60
        for tick, i in zip(ticks, seen, strict=True)
        if i > 0
    ]
    if not ages:
        return {"status": "no_data", "slo_minutes": SLO_MINUTES}
    p95 = float(np.percentile(ages, 95))
    return {
        "status": "ok" if p95 <= SLO_MINUTES else "breach",
        "p95_minutes": round(p95, 1),
        "slo_minutes": SLO_MINUTES,
        "samples": len(ages),
    }


def snapshot(connection: psycopg.Connection[Any]) -> dict[str, Any]:
    incidents = connection.execute(
        "select uid::text, service_slug, external_id, impact, created_at, resolved_at,"
        " backfilled, content_hash from incident order by uid"
    ).fetchall()
    updates = connection.execute(
        "select uid::text, incident_uid::text, status, created_at, content_hash"
        " from incident_update order by uid"
    ).fetchall()
    services = connection.execute(
        "select slug, role, category, platform from service order by slug"
    ).fetchall()
    now = datetime.now(UTC)
    return {
        "schema": 1,
        "generated_at": now.isoformat(),
        "services": services,
        "incidents": incidents,
        "updates": updates,
        "service_stats": service_stats.compute(((i[1], i[4], i[3], i[6]) for i in incidents), now),
    }


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(os.environ["NEON_READONLY_URL"]) as connection:
        data = snapshot(connection)
        runs = connection.execute(
            "select finished_at from ingest_run where finished_at is not null"
        ).fetchall()
        # PLAN 9: the one published file with text, short excerpts of cleared services only
        index = entries(connection.execute(ROWS, (sorted(cleared_slugs(*REVIEWS)),)))
    (out / "search-index.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    raw = json.dumps(data, default=str, sort_keys=True, separators=(",", ":")).encode()
    (out / "snapshot.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    (out / "snapshot.sha256").write_text(hashlib.sha256(raw).hexdigest() + "\n")
    result = freshness([r[0] for r in runs], datetime.now(UTC))
    result["incidents"] = len(data["incidents"])
    (out / "slo.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
