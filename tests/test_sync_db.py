"""Sync needs two databases: TEST_DATABASE_URL (VM-like, all migrations) and TEST_NEON_URL
(shared migrations only). Both must be named *scratch*."""

import os
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest

from analysis import sync

VM = os.environ.get("TEST_DATABASE_URL", "")
NEON = os.environ.get("TEST_NEON_URL", "")
pytestmark = pytest.mark.skipif(not (VM and NEON), reason="TEST_DATABASE_URL/TEST_NEON_URL not set")

Pair = tuple[psycopg.Connection[Any], psycopg.Connection[Any]]


@pytest.fixture
def dbs() -> Iterator[Pair]:
    assert "scratch" in VM and "scratch" in NEON, "refusing to touch non-scratch databases"
    with psycopg.connect(NEON, autocommit=True) as neon, psycopg.connect(VM, autocommit=True) as vm:
        for db in (neon, vm):
            db.execute("truncate service, release cascade")
        vm.execute("truncate sync_cursor")
        neon.execute(
            "insert into service values"
            " ('s', 'S', 'c', 'upstream', 'statuspage', 'https://s.test', now())"
        )
        yield neon, vm


def add_incident(neon: psycopg.Connection[Any], number: int, title: str, digest: str) -> None:
    neon.execute(
        "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
        " ingest_mode, first_seen_at, available_at, content_hash) values"
        " (gen_random_uuid(), 's', %s, %s, 'minor', now(), 'live', now(), now(), %s)"
        " on conflict (service_slug, external_id) do update set title = excluded.title,"
        " content_hash = excluded.content_hash",
        (str(number), title, digest),
    )


def title_of(db: psycopg.Connection[Any], number: int) -> str:
    row = db.execute("select title from incident where external_id = %s", (str(number),))
    found = row.fetchone()
    assert found is not None
    return str(found[0])


def count(db: psycopg.Connection[Any]) -> int:
    row = db.execute("select count(*) from incident").fetchone()
    assert row is not None
    return int(row[0])


def test_pull_is_idempotent_sees_edits_and_never_deletes(dbs: Pair) -> None:
    neon, vm = dbs
    for n in range(1, 251):
        add_incident(neon, n, f"t{n}", f"h{n}")
    first = sync.run(neon, vm)
    assert first["pulled"]["incident"] == 250 and count(vm) == 250
    assert vm.execute("select count(*) from release").fetchone() == (1,)

    assert sync.pull(neon, vm)["incident"] == sync.OVERLAP  # nothing new: only the overlap
    assert count(vm) == 250

    add_incident(neon, 7, "edited in neon", "h7b")
    sync.pull(neon, vm)
    assert title_of(vm, 7) == "edited in neon" and title_of(vm, 8) == "t8"
    assert count(vm) == 250

    neon.execute("delete from incident where external_id = '3'")
    sync.pull(neon, vm)
    assert count(vm) == 250  # deletes are not mirrored


def test_release_is_written_last_so_a_failed_stage_leaves_none(
    dbs: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    neon, vm = dbs

    def boom(_: object) -> str:
        raise RuntimeError("stage failed")

    monkeypatch.setitem(sync.STAGES, "extract (3.6)", boom)
    with pytest.raises(RuntimeError):
        sync.run(neon, vm)
    assert vm.execute("select count(*) from release").fetchone() == (0,)


def test_release_is_copied_to_neon_once(dbs: Pair) -> None:
    neon, vm = dbs
    release_id = sync.run(neon, vm)["release"]
    sync.publish_release(vm, neon, release_id)
    sync.publish_release(vm, neon, release_id)
    assert neon.execute("select release_id from release").fetchall() == [(release_id,)]
