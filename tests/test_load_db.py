"""Idempotency against a real database. Needs TEST_DATABASE_URL pointing at a migrated scratch
database (CI's migrations job provides one); skipped otherwise."""

import gzip
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from collector.load import load

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

SERVICE = {
    "slug": "example-host",
    "name": "Example",
    "category": "c",
    "role": "downstream",
    "platform": "statuspage",
    "status_url": "https://example.test",
}
FIXTURE = Path(__file__).parents[1] / "collector" / "fixtures" / "statuspage_basic.json"


@pytest.fixture
def db() -> Iterator[psycopg.Connection[Any]]:
    assert URL and "scratch" in URL, "refusing to write to a non-scratch database"
    with psycopg.connect(URL, autocommit=True) as connection:
        connection.execute("truncate service, quarantine cascade")
        yield connection


def write_raw(raw: Path, payloads: list[Any]) -> None:
    folder = raw / "example-host" / "incidents"
    folder.mkdir(parents=True, exist_ok=True)
    for payload in payloads:
        path = folder / f"{payload['id']}.json.gz"
        path.write_bytes(gzip.compress(json.dumps(payload).encode()))


def snapshot(db: psycopg.Connection[Any]) -> list[Any]:
    return [
        db.execute(query).fetchall()
        for query in (
            "select uid, content_hash, change_seq, first_seen_at from incident order by uid",
            "select uid, content_hash, change_seq from incident_update order by uid",
            "select count(*) from incident_version",
            "select count(*) from incident_component",
            "select count(*) from quarantine",
        )
    ]


def test_loading_twice_changes_nothing_and_an_edit_is_seen(
    db: psycopg.Connection[Any], tmp_path: Path
) -> None:
    payloads = json.loads(FIXTURE.read_text(encoding="utf-8"))["payloads"]
    write_raw(tmp_path, [*payloads, {"id": "broken"}])
    assert load(db, [SERVICE], tmp_path) == {"example-host": (3, 1)}
    first = snapshot(db)
    load(db, [SERVICE], tmp_path)
    assert snapshot(db) == first

    payloads[0]["name"] = "edited title"
    write_raw(tmp_path, payloads)
    load(db, [SERVICE], tmp_path)
    changed = {row[0]: row for row in snapshot(db)[0]}
    moved = [row for row in first[0] if changed[row[0]][2] > row[2]]
    assert len(moved) == 1
    assert changed[moved[0][0]][3] == moved[0][3]  # first_seen_at is kept
    assert snapshot(db)[2] == [(4,)]  # a new version only for the edited incident
