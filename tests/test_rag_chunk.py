import os
from collections.abc import Sequence

import psycopg
import pytest

from analysis import jobs
from rag import chunk, embed

URL = os.environ.get("TEST_DATABASE_URL", "")


def test_short_text_is_one_piece_and_long_text_overlaps_without_losing_words() -> None:
    assert chunk.split("  hello world ") == ["hello world"]
    words = [f"w{i}" for i in range(1200)]
    pieces = chunk.split(" ".join(words))
    assert len(pieces) > 1 and all(len(p) <= chunk.MAX_CHARS for p in pieces)
    assert set(words) <= {w for p in pieces for w in p.split()}  # no word is lost
    assert pieces[0].split()[-1] in pieces[1].split()  # the overlap repeats the tail


def test_chunk_ids_are_stable_and_text_names_the_service() -> None:
    assert chunk.chunk_uid("u", 0) == chunk.chunk_uid("u", 0) != chunk.chunk_uid("u", 1)
    text = chunk.chunk_text("Acme", "API errors", "investigating", "body", 0, 1)
    assert text.startswith("Acme: API errors [investigating]") and "part" not in text


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_chunks_and_embeddings_are_idempotent_and_queued_once() -> None:
    assert "scratch" in URL
    incident = "00000000-0000-0000-0000-0000000000a1"
    update = "00000000-0000-0000-0000-0000000000a2"

    def fake(texts: Sequence[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * 383 for _ in texts]

    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("truncate service, job cascade")
        db.execute(
            "insert into service values"
            " ('s','Acme','c','downstream','statuspage','https://s.test',now())"
        )
        db.execute(
            "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
            " ingest_mode, first_seen_at, available_at, content_hash) values"
            " (%s,'s','x','API errors','minor',now(),'backfill',now(),now(),'h')",
            (incident,),
        )
        db.execute(
            "insert into incident_update (uid, incident_uid, external_id, status, body, created_at,"
            " first_seen_at, available_at, content_hash) values"
            " (%s,%s,'u','investigating','We see elevated errors',now(),now(),now(),'h')",
            (update, incident),
        )
        assert chunk.build_chunks(db) == 1 and chunk.build_chunks(db) == 0
        assert embed.enqueue_missing(db) == 1 and embed.enqueue_missing(db) == 0
        assert jobs.status(db) == [("embed", "queued", 1)]
        assert jobs.work(URL, embed.JOB_KIND, embed.handler(fake)) == 1
        assert embed.enqueue_missing(db) == 0
        row = db.execute("select count(*) from embedding").fetchone()
        assert row == (1,)
