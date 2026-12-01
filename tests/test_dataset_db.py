"""Duration dataset: censoring rules, and the in-memory history equals the SQL helper."""

import os
import random
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest

from analysis.dataset import build, target
from analysis.history import InMemoryHistory, Past, history_as_of

URL = os.environ.get("TEST_DATABASE_URL", "")
needs_db = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
T0 = datetime(2025, 1, 1, tzinfo=UTC)
CUTOFF = T0 + timedelta(days=100)


def at(hours: float) -> datetime:
    return T0 + timedelta(hours=hours)


def test_target_rules() -> None:
    assert target(at(0), at(2), CUTOFF) == (120.0, True)
    assert target(at(0), at(24 * 20), CUTOFF) == (14 * 24 * 60.0, False)  # resolved after the cap
    assert target(at(0), None, CUTOFF) == (14 * 24 * 60.0, False)  # open for longer than the cap
    late = CUTOFF - timedelta(hours=3)
    assert target(late, None, CUTOFF) == (180.0, False)  # still open at the data cutoff


@pytest.fixture
def db() -> Iterator[psycopg.Connection[Any]]:
    assert "scratch" in URL
    with psycopg.connect(URL, autocommit=True) as connection:
        connection.execute("truncate service cascade")
        connection.execute(
            "insert into service values"
            " ('s','S','c','downstream','statuspage','https://s.test',now()),"
            " ('t','T','c','downstream','statuspage','https://t.test',now())"
        )
        yield connection


def add(
    db: psycopg.Connection[Any], n: int, service: str, start: float, end: float | None, late: bool
) -> None:
    uid = f"00000000-0000-0000-0000-0000000003{n:02d}"
    db.execute(
        "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
        " resolved_at, backfilled, ingest_mode, first_seen_at, available_at, content_hash)"
        " values (%s,%s,%s,'t','minor',%s,%s,%s,'backfill',now(),%s,'h')",
        (uid, service, str(n), at(start), at(end) if end is not None else None, late, at(start)),
    )
    db.execute(
        "insert into incident_update (uid, incident_uid, external_id, status, body, created_at,"
        " first_seen_at, available_at, content_hash)"
        " values (%s,%s,'u','investigating','first words',%s,now(),now(),'h')",
        (uid.replace("0003", "0004"), uid, at(start + 0.1)),
    )


@needs_db
def test_rows_use_only_first_update_features_and_skip_late_posted_incidents(
    db: psycopg.Connection[Any],
) -> None:
    add(db, 1, "s", 0, 1, False)
    add(db, 2, "s", 10, 12, False)
    add(db, 3, "s", 20, 21, True)  # late-posted: left out
    add(db, 4, "s", 30, None, False)  # open at the cutoff
    rows = build(db, CUTOFF)
    assert [r.incident_uid[-2:] for r in rows] == ["01", "02", "04"]
    second = rows[1]
    assert second.features["provider_median_min"] == pytest.approx(60.0)  # incident 1 only
    assert second.minutes == pytest.approx(114.0) and second.event
    assert rows[2].event is False and rows[2].minutes == 14 * 24 * 60.0
    # a later resolution of incident 4 never changes an earlier row's features
    db.execute("update incident set resolved_at = %s where external_id = '4'", (at(31),))
    assert build(db, CUTOFF)[1].features == second.features


@needs_db
def test_in_memory_history_matches_the_sql_helper(db: psycopg.Connection[Any]) -> None:
    rng = random.Random(3)
    for n in range(1, 41):
        start = rng.uniform(0, 500)
        add(db, n, rng.choice("st"), start, start + rng.uniform(0.2, 40), False)
    pasts = [
        Past(*row)
        for row in db.execute(
            "select uid::text, service_slug, impact, created_at, available_at, resolved_at"
            " from incident"
        )
    ]
    store = InMemoryHistory(pasts)
    for _ in range(30):
        service, when = rng.choice("st"), at(rng.uniform(0, 540))
        assert store.as_of(service, when) == history_as_of(db, service, when)
