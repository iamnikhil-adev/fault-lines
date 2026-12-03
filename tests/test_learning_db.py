"""Pre-labelling and the weekly sample against a scratch database (TEST_DATABASE_URL, *scratch*)."""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from analysis.learning import prelabel, providers, state, weekly

VM = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not VM, reason="TEST_DATABASE_URL not set")
OFFERED = ["cloudflare"]


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[psycopg.Connection[Any]]:
    assert "scratch" in VM, "refusing to touch a non-scratch database"
    monkeypatch.setattr(state, "STATE", tmp_path)
    monkeypatch.setattr(state, "READY", tmp_path / "ready")
    monkeypatch.setattr(state, "HALT", tmp_path / "halt")
    monkeypatch.setattr(state, "LOG", tmp_path / "log")
    monkeypatch.setattr(weekly, "QUEUES", tmp_path)
    monkeypatch.setattr(weekly, "RESULTS", tmp_path)
    state.READY.write_text("ok")
    with psycopg.connect(VM, autocommit=True) as db:
        db.execute("truncate service, release cascade")
        db.execute(
            "insert into service values"
            " ('s', 'S', 'c', 'upstream', 'statuspage', 'https://s.test', now())"
        )
        db.execute(
            "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
            " ingest_mode, first_seen_at, available_at, content_hash) values"
            " ('00000000-0000-0000-0000-000000000001', 's', '1', 't', 'minor', now(), 'live',"
            " now(), now(), 'h')"
        )
        for n in range(25):
            db.execute(
                "insert into incident_update (uid, incident_uid, external_id, status, body,"
                " created_at, first_seen_at, available_at, content_hash) values"
                " (gen_random_uuid(), '00000000-0000-0000-0000-000000000001', %s, 'investigating',"
                " %s, now(), now(), now(), 'h')",
                (str(n), f"update {n}"),
            )
        yield db


def answering(named_every: int = 2) -> providers.Call:
    def call(_system: str, user: str) -> str:
        count = user.count("--- update id")
        labels = [
            {
                "id": n,
                "upstream_named": "cloudflare" if n % named_every == 0 else "none",
                "stated_start_at": None,
            }
            for n in range(1, count + 1)
        ]
        return json.dumps({"labels": labels})

    return call


def refusing(error: Exception) -> providers.Call:
    def call(_system: str, _user: str) -> str:
        raise error

    return call


def test_a_rate_limited_primary_falls_back_and_every_label_records_its_provider(
    db: psycopg.Connection[Any],
) -> None:
    chain = [
        providers.Provider("gemini", "m1", refusing(providers.RateLimited("429")), 450),
        providers.Provider("gemini", "m2", answering(), 450),
        providers.Provider("grok", "g", answering(), 50),
    ]
    out = prelabel.run(db, chain, OFFERED, size=10, pause=0)
    assert out["labelled"] == {"gemini:m2": 25} and out["left_queued"] == 0
    models = db.execute("select distinct provider, model from prelabel").fetchall()
    assert models == [("gemini", "m2")]
    assert db.execute("select count(*) from label").fetchone() == (
        0,
    )  # never mixed with human labels


def test_daily_request_caps_stop_the_run_and_leave_the_rest_queued(
    db: psycopg.Connection[Any],
) -> None:
    chain = [
        providers.Provider("gemini", "m1", answering(), 1),
        providers.Provider("grok", "g", answering(), 1),
    ]
    out = prelabel.run(db, chain, OFFERED, size=10, pause=0)
    assert out["labelled"] == {"gemini:m1": 10, "grok:g": 10} and out["left_queued"] == 5
    again = prelabel.run(db, chain, OFFERED, size=10, pause=0)  # same day: both capped
    assert again["labelled"] == {} and again["left_queued"] == 5


def test_nothing_runs_without_the_ready_flag_or_while_halted(db: psycopg.Connection[Any]) -> None:
    chain = [providers.Provider("gemini", "m1", answering(), 450)]
    state.READY.unlink()
    assert "site_ready" in prelabel.run(db, chain, OFFERED, pause=0)["skipped"]
    state.READY.write_text("ok")
    state.halt("test", state.HALT)
    assert "halted" in prelabel.run(db, chain, OFFERED, pause=0)["skipped"]
    assert db.execute("select count(*) from prelabel").fetchone() == (0,)


def test_the_weekly_sample_is_20_items_half_of_them_where_a_provider_was_named(
    db: psycopg.Connection[Any],
) -> None:
    prelabel.run(db, [providers.Provider("gemini", "m1", answering(), 450)], OFFERED, pause=0)
    assert "weekly-1.json" in weekly.sample(db)
    queue = json.loads((state.STATE / "weekly-1.json").read_text())
    assert queue["split"] == "weekly" and len(queue["items"]) == 20
    named = db.execute(
        "select count(*) from prelabel where upstream_named = 'cloudflare'"
        " and update_uid::text = any(%s)",
        (queue["items"],),
    ).fetchone()
    assert named == (10,)
    assert "weekly-2.json" not in weekly.sample(db)  # the 20 taken are not offered again
