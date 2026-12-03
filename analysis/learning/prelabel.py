"""Weekly pre-labelling of new updates by the free-tier LLM chain (Gemini, then Grok).

Labels go to `prelabel` (provider and model recorded per item), never to `label`, which holds
human labels only. Runs nothing unless the site-ready flag exists and the loop is not halted.
A provider that is rate-limited or unavailable is skipped for the rest of the run; whatever no
provider can take stays queued for the next run (never paid).
"""

import time
import uuid
from datetime import datetime
from typing import Any

import psycopg

from analysis.learning import providers as pv
from analysis.learning import state

Connection = psycopg.Connection[Any]
BATCH = 10  # updates per request: 158 a day is about 16 requests
PAUSE = 6.0  # seconds between requests, under 10 a minute

TODO = (
    "select u.uid::text, s.name, u.created_at, u.body from incident_update u"
    " join incident i on i.uid = u.incident_uid join service s on s.slug = i.service_slug"
    " where not i.backfilled and length(u.body) > 0"
    " and u.created_at > now() - interval '14 days'"  # not first_seen_at: that is the bulk load
    " and not exists (select 1 from prelabel p where p.update_uid = u.uid)"
    " and not exists (select 1 from label l where l.update_uid = u.uid)"
    " order by u.created_at limit %s"
)
USED = (
    "select count(distinct batch) from prelabel where provider = %s and model = %s"
    " and (labelled_at at time zone 'America/Los_Angeles')::date"
    "   = (now() at time zone 'America/Los_Angeles')::date"
)  # Gemini's daily quota resets at midnight Pacific


def run(
    connection: Connection,
    chain: list[pv.Provider],
    offered: list[str],
    size: int = BATCH,
    limit: int = 1000,
    pause: float = PAUSE,
) -> dict[str, Any]:
    if state.HALT.exists():
        return {"skipped": f"halted: {state.HALT.read_text().strip()}"}
    if not state.READY.exists():
        return {"skipped": "site_ready.flag is missing"}
    todo: list[tuple[str, str, datetime, str]] = connection.execute(TODO, (limit,)).fetchall()
    stopped: set[str] = set()
    by_provider: dict[str, int] = {}
    for start in range(0, len(todo), size):
        batch = todo[start : start + size]
        system, user = pv.batch_prompt([(p, t, b) for _, p, t, b in batch], offered)
        for provider in chain:
            used = connection.execute(USED, (provider.name, provider.model)).fetchone()
            if provider.id in stopped or (used and used[0] >= provider.request_cap):
                continue
            try:
                raw = provider.call(system, user)
            except (pv.RateLimited, pv.Unavailable) as why:
                stopped.add(provider.id)
                state.log("provider_stopped", provider=provider.id, why=str(why))
                continue
            labels = pv.parse_batch(raw, len(batch), offered)
            batch_id = uuid.uuid4()
            with connection.cursor() as cur:
                cur.executemany(
                    "insert into prelabel (update_uid, provider, model, prompt_version,"
                    " upstream_named, stated_start_at, batch) values (%s, %s, %s, %s, %s, %s, %s)"
                    " on conflict do nothing",
                    [
                        (
                            batch[n - 1][0],
                            provider.name,
                            provider.model,
                            pv.PROMPT_VERSION,
                            a["upstream_named"],
                            a["stated_start_at"],
                            batch_id,
                        )
                        for n, a in labels.items()
                    ],
                )
            by_provider[provider.id] = by_provider.get(provider.id, 0) + len(labels)
            time.sleep(pause)
            break
        else:
            break  # nothing can take the next batch: it waits for tomorrow
    left = len(todo) - sum(by_provider.values())
    state.log("prelabel", labelled=by_provider, left_queued=left)
    return {"labelled": by_provider, "left_queued": left}
