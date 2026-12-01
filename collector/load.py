"""Load data/raw/ into Postgres through the canonical normaliser. Idempotent.

Usage: python -m collector.load  (DATABASE_URL, default: the local VM database)
"""

import json
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from collector.backfill import CLOUD_FEEDS, RAW, load_saved, read_csv
from collector.normalise import ADAPTERS, Canonical, Result, clean
from collector.probe_candidates import OUT as CANDIDATES

DEFAULT_URL = "postgresql:///faultlines?host=/var/run/postgresql"
CLOUD_ADAPTER = {"google-cloud": "gcp", "amazon-web-services": "aws"}

INCIDENT = """
insert into incident (uid, service_slug, external_id, title, impact_raw, impact, created_at,
  resolved_at, backfilled, ingest_mode, first_seen_at, available_at, content_hash)
values (%(uid)s, %(service)s, %(external_id)s, %(title)s, %(impact_raw)s, %(impact)s,
  %(created_at)s, %(resolved_at)s, %(backfilled)s, 'backfill', now(), %(created_at)s,
  %(content_hash)s)
on conflict (service_slug, external_id) do update set
  title = excluded.title, impact_raw = excluded.impact_raw, impact = excluded.impact,
  created_at = excluded.created_at, resolved_at = excluded.resolved_at,
  backfilled = excluded.backfilled, content_hash = excluded.content_hash
where incident.content_hash is distinct from excluded.content_hash
"""
UPDATE = """
insert into incident_update (uid, incident_uid, external_id, status, body, created_at,
  first_seen_at, available_at, content_hash)
values (%(uid)s, %(incident_uid)s, %(external_id)s, %(status)s, %(body)s, %(created_at)s, now(),
  %(created_at)s, %(content_hash)s)
on conflict (incident_uid, external_id) do update set
  status = excluded.status, body = excluded.body, created_at = excluded.created_at,
  content_hash = excluded.content_hash
where incident_update.content_hash is distinct from excluded.content_hash
"""


def scrub(value: Any) -> Any:
    """Make a raw payload storable as jsonb (no NUL, no lone surrogates)."""
    if isinstance(value, str):
        return clean(value)
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, dict):
        return {clean(k): scrub(v) for k, v in value.items()}
    return value


def raw_payloads(slug: str, raw: Path) -> tuple[str, list[Any]]:
    """(adapter, payloads) for one service's saved files."""
    folder = raw / slug
    if slug not in CLOUD_FEEDS:
        return "statuspage", [load_saved(p) for p in sorted(folder.glob("incidents/*.json.gz"))]
    adapter = CLOUD_ADAPTER[slug]
    newest: dict[str, Any] = {}  # later feed copies win
    for path in sorted(folder.glob("feed-*.json.gz")):
        feed = load_saved(path)
        items = feed if adapter == "gcp" else [e for events in feed.values() for e in events]
        newest |= {str(i.get("id") or i.get("arn")): i for i in items}
    return adapter, list(newest.values())


def store(
    connection: psycopg.Connection[Any],
    service: dict[str, str],
    adapter: str,
    result: Result,
    raw_by_id: dict[str, Any],
) -> None:
    """One service in one transaction."""
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(
            "insert into service (slug, name, category, role, platform, status_url, included_at)"
            " values (%(slug)s, %(name)s, %(category)s, %(role)s, %(platform)s, %(status_url)s,"
            " now()) on conflict (slug) do nothing",
            service,
        )
        incidents: list[Canonical] = result.incidents
        cursor.executemany(INCIDENT, incidents)
        cursor.executemany(
            UPDATE, [u | {"incident_uid": i["uid"]} for i in incidents for u in i["updates"]]
        )
        cursor.executemany(
            "insert into incident_component (incident_uid, name) values (%s, %s)"
            " on conflict do nothing",
            [(i["uid"], name) for i in incidents for name in i["components"]],
        )
        cursor.executemany(
            "insert into incident_version (incident_uid, fetched_at, content_hash, raw_jsonb)"
            " values (%s, now(), %s, %s) on conflict do nothing",
            [
                (i["uid"], i["content_hash"], Jsonb(scrub(raw_by_id[i["external_id"]])))
                for i in incidents
            ],
        )
        cursor.execute(
            "delete from quarantine where source = %s and service_slug = %s",
            (adapter, service["slug"]),
        )
        cursor.executemany(
            "insert into quarantine (source, service_slug, reason, payload)"
            " values (%(source)s, %(service_slug)s, %(reason)s, %(payload)s)",
            result.quarantine,
        )


def load(
    connection: psycopg.Connection[Any], services: Iterable[dict[str, str]], raw: Path = RAW
) -> dict[str, tuple[int, int]]:
    """slug -> (incidents, quarantined)."""
    counts = {}
    for service in services:
        adapter, payloads = raw_payloads(service["slug"], raw)
        if not payloads:
            continue
        result = ADAPTERS[adapter](service["slug"], payloads)
        raw_by_id = {str(p.get("arn") or p.get("id")): p for p in payloads if isinstance(p, dict)}
        store(connection, service, adapter, result, raw_by_id)
        counts[service["slug"]] = (len(result.incidents), len(result.quarantine))
    return counts


def main() -> None:
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    with psycopg.connect(url, autocommit=True) as connection:
        counts = load(connection, read_csv(CANDIDATES))
    print(json.dumps(counts, indent=2))
    print("services", len(counts), "incidents", sum(c[0] for c in counts.values()))


if __name__ == "__main__":
    main()
