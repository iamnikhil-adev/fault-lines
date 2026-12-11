"""No source text and no uncleared service may leave in the research snapshot.
Needs TEST_DATABASE_URL (all migrations), named *scratch*."""

import gzip
import os
from pathlib import Path

import psycopg
import pytest

from analysis.extract import PROMPT_VERSION
from analysis.research_snapshot import export, figures, load, same

URL = os.environ.get("TEST_DATABASE_URL", "")
needs_db = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

CLEARED, UNCLEARED = "ovhcloud", "not-cleared-service"
SECRETS = ("SECRETTITLE", "SECRETBODY", "SECRETPART", "SECRETNAMED", UNCLEARED)


def seed(db: psycopg.Connection[tuple[object, ...]], slug: str, number: int) -> None:
    incident, update, chunk = (f"00000000-0000-0000-000{k}-00000000000{number}" for k in "123")
    db.execute(
        "insert into service (slug, name, category, role, platform, status_url, included_at)"
        " values (%s, %s, 'c', 'upstream', 'statuspage', 'https://x.test', now())",
        (slug, slug),
    )
    db.execute(
        "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
        " backfilled, ingest_mode, first_seen_at, available_at, content_hash) values"
        " (%s, %s, 'e', 'SECRETTITLE', 'minor', now(), false, 'live', now(), now(), 'h')",
        (incident, slug),
    )
    db.execute(
        "insert into incident_update (uid, incident_uid, external_id, status, body, created_at,"
        " first_seen_at, available_at, content_hash) values"
        " (%s, %s, 'u', 'resolved', 'SECRETBODY', now(), now(), now(), 'h')",
        (update, incident),
    )
    db.execute("insert into incident_component values (%s, 'SECRETPART')", (incident,))
    db.execute(
        "insert into chunk (uid, update_uid, body, content_hash)"
        " values (%s, %s, 'SECRETBODY', 'h')",
        (chunk, update),
    )
    db.execute("insert into embedding values (%s, 'm', %s::halfvec)", (chunk, str([0.5] * 384)))
    db.execute(
        "insert into extraction (update_uid, model, model_revision, prompt_version,"
        " upstream_named) values (%s, 'm', 'r', %s, 'SECRETNAMED')",
        (update, PROMPT_VERSION),
    )


@needs_db
def test_export_keeps_text_and_uncleared_services_home(tmp_path: Path) -> None:
    assert "scratch" in URL, "refusing to touch a non-scratch database"
    try:
        with psycopg.connect(URL) as db:
            db.execute("truncate service cascade")
            seed(db, CLEARED, 1)
            seed(db, UNCLEARED, 2)
        with psycopg.connect(URL) as db:
            manifest = export(db, tmp_path)
        everything = b"".join(gzip.decompress(p.read_bytes()) for p in tmp_path.glob("*.gz"))
        assert [s for s in SECRETS if s.encode() in everything] == []
        assert set(manifest["rows"].values()) == {1, 0}  # one cleared service, no prediction
        with psycopg.connect(URL) as db:
            db.execute("truncate service cascade")
            load(db, tmp_path)
            assert db.execute("select body from incident_update").fetchall() == [("x" * 10,)]
    finally:
        with psycopg.connect(URL) as db:
            db.execute("truncate service cascade")


def test_duration_table_allows_small_drift_only() -> None:
    def table(n: int, c_index: float) -> str:
        row = f"| hazard net | {n} | 1.3% | {c_index} | 0.853 | 0.78, 0.74 |"
        return f"## Duration models\n\n### test\n\n{row}\n"

    published = figures("x.md", table(26877, 0.647))
    assert same("x.md", published, figures("x.md", table(27000, 0.646)))
    assert not same("x.md", published, figures("x.md", table(26877, 0.64)))
    assert not same("x.md", published, figures("x.md", table(20000, 0.647)))
    assert not same("x.md", {}, {})
