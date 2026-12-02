"""Optional Neon writer for the Appwrite collector (standard library only).

Dormant unless the function variable NEON_COLLECTOR_URL is set. It sends the same upserts as
worker/src/flush.ts through Neon's HTTP SQL endpoint, as one transaction (a batch)."""

import json
import os
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

ENV = "NEON_COLLECTOR_URL"
SHARD = -1  # ingest_run.shard for rows written by this collector (the Worker uses 0 to 29)

INCIDENT = """insert into incident (uid, service_slug, external_id, title, impact_raw, impact,
  created_at, resolved_at, backfilled, ingest_mode, first_seen_at, available_at, content_hash)
  values ($1, $2, $3, $4, $5, $6, $7, $8, $9, 'live', now(), now(), $10)
  on conflict (service_slug, external_id) do update set title = excluded.title,
  impact_raw = excluded.impact_raw, impact = excluded.impact, created_at = excluded.created_at,
  resolved_at = excluded.resolved_at, backfilled = excluded.backfilled,
  content_hash = excluded.content_hash
  where incident.content_hash is distinct from excluded.content_hash"""
UPDATE = """insert into incident_update (uid, incident_uid, external_id, status, body,
  created_at, first_seen_at, available_at, content_hash)
  values ($1, $2, $3, $4, $5, $6, now(), now(), $7)
  on conflict (incident_uid, external_id) do update set status = excluded.status,
  body = excluded.body, created_at = excluded.created_at, content_hash = excluded.content_hash
  where incident_update.content_hash is distinct from excluded.content_hash"""
COMPONENT = """insert into incident_component (incident_uid, name) values ($1, $2)
  on conflict do nothing"""
QUARANTINE = """insert into quarantine (source, service_slug, reason, payload)
  values ($1, $2, $3, $4)"""
RUN = """insert into ingest_run (shard, started_at, finished_at, hosts_ok, hosts_failed,
  hosts_skipped_breaker, rows_new) values ($1, $2, $3, $4, $5, $6, $7)"""

Post = Callable[[str, dict[str, str], bytes], Any]


def statements(
    incidents: list[dict[str, Any]],
    quarantine: list[dict[str, str]],
    run: dict[str, Any],
) -> list[dict[str, Any]]:
    """The upserts for one flush, in the order flush.ts sends them; the last is the run row."""
    out: list[dict[str, Any]] = []
    for i in incidents:
        out.append(
            {
                "query": INCIDENT,
                "params": [
                    i["uid"],
                    i["service"],
                    i["external_id"],
                    i["title"],
                    i["impact_raw"],
                    i["impact"],
                    i["created_at"],
                    i["resolved_at"],
                    i["backfilled"],
                    i["content_hash"],
                ],
            }
        )
        for u in i["updates"]:
            params = [u["uid"], i["uid"], u["external_id"], u["status"], u["body"]]
            params += [u["created_at"], u["content_hash"]]
            out.append({"query": UPDATE, "params": params})
        out += [{"query": COMPONENT, "params": [i["uid"], name]} for name in i["components"]]
    for q in quarantine:
        params = [q["source"], q["service_slug"], q["reason"], q["payload"]]
        out.append({"query": QUARANTINE, "params": params})
    out.append(
        {
            "query": RUN,
            "params": [
                SHARD,
                run["started_at"],
                run["finished_at"],
                run["hosts_ok"],
                run["hosts_failed"],
                run["hosts_skipped_breaker"],
                len(incidents),
            ],
        }
    )
    return out


def _post(url: str, headers: dict[str, str], body: bytes) -> Any:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=60) as reply:
        return json.loads(reply.read())


def send(connection: str, batch: list[dict[str, Any]], post: Post = _post) -> int:
    """Run the batch as one transaction. Raises on any error; returns the statements sent."""
    host = urllib.parse.urlsplit(connection).hostname
    if not host:
        raise ValueError("not a connection string")
    headers = {"Content-Type": "application/json", "Neon-Connection-String": connection}
    reply = post(f"https://{host}/sql", headers, json.dumps({"queries": batch}).encode())
    results = reply.get("results") if isinstance(reply, dict) else None
    if not isinstance(results, list) or len(results) != len(batch):
        raise RuntimeError("Neon answered without one result per statement")
    return len(batch)


def configured() -> str | None:
    return os.environ.get(ENV) or None
