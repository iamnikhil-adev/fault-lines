"""Duration dataset (PLAN 8.3): one row per incident, features from its first update only.

Target: minutes from the first update's post to resolution. A resolution later than 14 days, or
no resolution by the data cutoff, makes the row censored (event = False) at min(elapsed, 14 days).
Late-posted incidents (PLAN 3.4, `backfilled`) are left out. Other incidents are read only
through `InMemoryHistory`, which mirrors `history_as_of`.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import psycopg

from analysis.history import FirstUpdate, InMemoryHistory, Past, features

CAP = timedelta(days=14)


@dataclass(frozen=True)
class Row:
    incident_uid: str
    service: str
    posted_at: datetime
    features: dict[str, Any]
    minutes: float  # observed or censored duration
    event: bool  # True = resolution seen within the cap
    update_uid: str = ""  # the first update, whose text embedding the text-aware model uses


def target(
    posted_at: datetime, resolved_at: datetime | None, cutoff: datetime
) -> tuple[float, bool]:
    """(minutes, event) for one incident."""
    if resolved_at is not None and resolved_at - posted_at <= CAP:
        return max((resolved_at - posted_at).total_seconds(), 0.0) / 60, True
    end = resolved_at if resolved_at is not None else cutoff
    return min(end - posted_at, CAP).total_seconds() / 60, False


def build(connection: psycopg.Connection[Any], cutoff: datetime) -> list[Row]:
    pasts = [
        Past(*row)
        for row in connection.execute(
            "select uid::text, service_slug, impact, created_at, available_at, resolved_at"
            " from incident"
        )
    ]
    store = InMemoryHistory(pasts)
    outcomes = {p.uid: p.resolved_at for p in pasts}
    rows = connection.execute(
        "select i.uid::text, i.service_slug, f.created_at, f.body, f.uid::text,"
        " coalesce((select array_agg(c.name order by c.name) from incident_component c"
        "   where c.incident_uid = i.uid), '{}')"
        " from incident i join lateral (select u.uid, u.created_at, u.body from incident_update u"
        "   where u.incident_uid = i.uid order by u.created_at, u.uid limit 1) f on true"
        " where not i.backfilled order by i.uid"
    ).fetchall()
    out = []
    for uid, service, posted_at, body, update_uid, components in rows:
        first = FirstUpdate(service, posted_at, body, tuple(components))
        history = store.as_of(service, posted_at, exclude=uid)
        minutes, event = target(posted_at, outcomes[uid], cutoff)
        out.append(
            Row(uid, service, posted_at, features(first, history), minutes, event, update_uid)
        )
    return out
