"""Leakage tests (PLAN 15). Database part needs TEST_DATABASE_URL (migrated scratch database)."""

import ast
import dataclasses
import os
import random
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pytest

from analysis.history import FirstUpdate, features, history_as_of

URL = os.environ.get("TEST_DATABASE_URL", "")
needs_db = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
T0 = datetime(2025, 1, 1, tzinfo=UTC)


def at(hours: float) -> datetime:
    return T0 + timedelta(hours=hours)


@pytest.fixture
def db() -> Iterator[psycopg.Connection[Any]]:
    assert "scratch" in URL, "refusing to write to a non-scratch database"
    with psycopg.connect(URL, autocommit=True) as connection:
        connection.execute("truncate service cascade")
        connection.execute(
            "insert into service values"
            " ('s','S','c','downstream','statuspage','https://s.test',now())"
        )
        yield connection


def add(db: psycopg.Connection[Any], n: int, created: float, resolved: float | None) -> None:
    db.execute(
        "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
        " resolved_at, ingest_mode, first_seen_at, available_at, content_hash)"
        " values (gen_random_uuid(), 's', %s, 't', 'minor', %s, %s, 'backfill', now(), %s, 'h')",
        (str(n), at(created), at(resolved) if resolved is not None else None, at(created)),
    )


@needs_db
def test_every_row_was_available_and_future_resolutions_look_open(
    db: psycopg.Connection[Any],
) -> None:
    rng = random.Random(1)
    for n in range(60):
        start = rng.uniform(0, 1000)
        add(db, n, start, start + rng.uniform(0.1, 30))
    for _ in range(25):
        as_of = at(rng.uniform(0, 1000))
        for past in history_as_of(db, "s", as_of):
            assert past.available_at <= as_of
            assert past.resolved_at is None or past.resolved_at <= as_of


@needs_db
def test_a_planted_future_resolution_changes_no_feature(db: psycopg.Connection[Any]) -> None:
    add(db, 1, 0, 2)  # resolved before the scored incident
    add(db, 2, 10, 500)  # still open when the scored incident is posted
    first = FirstUpdate("s", at(20), "we are investigating", ("API",))
    before = features(first, history_as_of(db, "s", first.posted_at))
    db.execute("update incident set resolved_at = %s where external_id = '2'", (at(21),))
    changed = features(first, history_as_of(db, "s", first.posted_at))
    db.execute("update incident set resolved_at = %s where external_id = '2'", (at(9999),))
    far = features(first, history_as_of(db, "s", first.posted_at))
    assert before == changed == far
    assert before["open_same_service"] == 1 and before["provider_median_min"] == 120.0


def test_feature_input_has_no_outcome_fields() -> None:
    names = {f.name for f in dataclasses.fields(FirstUpdate)}
    assert names.isdisjoint({"impact", "title", "resolved_at", "stated_start_at", "created_at"})


def test_feature_modules_never_read_outcome_fields() -> None:
    """Static guard for the feature modules added in step 4.4 (analysis/features*.py)."""
    banned = {"resolved_at", "impact_raw"}
    for path in Path(__file__).parents[1].glob("analysis/features*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}.isdisjoint(banned)
