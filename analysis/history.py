"""The only way features may read other incidents (PLAN 3.4, 15).

`history_as_of` returns incidents known at `as_of` (available_at <= as_of) and shows any
resolution after `as_of` as still open, so a later outcome can never leak into a feature.
"""

from dataclasses import dataclass
from datetime import datetime
from statistics import median
from typing import Any

import psycopg

QUERY = """
select uid::text, service_slug, impact, created_at, available_at,
       case when resolved_at <= %(as_of)s then resolved_at end as resolved_at
from incident
where service_slug = %(service)s and available_at <= %(as_of)s
order by created_at, uid
"""


@dataclass(frozen=True)
class Past:
    uid: str
    service: str
    impact: str
    created_at: datetime
    available_at: datetime
    resolved_at: datetime | None  # None = open as of the query time


@dataclass(frozen=True)
class FirstUpdate:
    """All a duration feature may use about the incident being scored (PLAN 3.4): its first
    update. Its impact, title, resolved_at and extracted start are deliberately absent."""

    service: str
    posted_at: datetime
    body: str
    components: tuple[str, ...]


def history_as_of(connection: psycopg.Connection[Any], service: str, as_of: datetime) -> list[Past]:
    rows = connection.execute(QUERY, {"service": service, "as_of": as_of}).fetchall()
    return [Past(*row) for row in rows]


def past_median_minutes(history: list[Past]) -> float | None:
    """Median duration of the service's incidents already resolved in `history`."""
    done = [
        (p.resolved_at - p.created_at).total_seconds() / 60
        for p in history
        if p.resolved_at is not None
    ]
    return median(done) if done else None


def features(first: FirstUpdate, history: list[Past]) -> dict[str, Any]:
    """Tabular features for one incident. `history` must come from history_as_of(posted_at)."""
    return {
        "provider_median_min": past_median_minutes(history),
        "open_same_service": sum(p.resolved_at is None for p in history),
        "hour": first.posted_at.hour,
        "weekday": first.posted_at.weekday(),
        "n_components": len(first.components),
        "body_chars": len(first.body),
    }
