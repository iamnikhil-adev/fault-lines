import os
from collections.abc import Sequence
from datetime import UTC, datetime

import psycopg
import pytest

from rag import chunk
from rag.embed import REVISION
from rag.search import fuse, or_query, search

URL = os.environ.get("TEST_DATABASE_URL", "")


def test_fusion_rewards_agreement_and_breaks_ties_by_id() -> None:
    fused = fuse([["a", "b", "c"], ["b", "a", "d"]])
    assert [uid for uid, _ in fused][:2] == ["a", "b"]  # both lists rank a and b high; tie -> id
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 62)
    assert {uid for uid, _ in fused} == {"a", "b", "c", "d"}


def test_a_question_becomes_an_or_query_of_its_longer_words() -> None:
    assert (
        or_query("Why did the S3 and EC2 APIs fail?")
        == "Why or did or the or and or EC2 or APIs or fail"
    )


def unit(i: int) -> list[float]:
    vector = [0.0] * 384
    vector[i] = 1.0
    return vector


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_hybrid_search_combines_both_rankings_and_applies_filters() -> None:
    assert "scratch" in URL
    texts = {
        "u1": ("Acme", "2025-01-10", "database failover caused elevated errors", 0),
        "u2": ("Acme", "2025-03-10", "network partition in us-east-1", 1),
        "u3": ("Beta", "2025-03-11", "database latency from the cloud provider", 2),
    }
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("truncate service cascade")
        for slug, name in (("acme", "Acme"), ("beta", "Beta")):
            db.execute(
                "insert into service values"
                " (%s,%s,'c','downstream','statuspage','https://s.test',now())",
                (slug, name),
            )
        for n, (key, (name, when, body, axis)) in enumerate(texts.items(), start=1):
            incident = f"00000000-0000-0000-0000-00000000001{n}"
            update = f"00000000-0000-0000-0000-00000000002{n}"
            db.execute(
                "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
                " ingest_mode, first_seen_at, available_at, content_hash) values"
                " (%s,%s,%s,'t','minor',%s,'backfill',now(),now(),'h')",
                (incident, name.lower(), key, when),
            )
            db.execute(
                "insert into incident_update (uid, incident_uid, external_id, status, body,"
                " created_at, first_seen_at, available_at, content_hash) values"
                " (%s,%s,'u','investigating',%s,%s,now(),now(),'h')",
                (update, incident, body, when),
            )
            uid = chunk.chunk_uid(update, 0)
            db.execute(
                "insert into chunk (uid, update_uid, body, content_hash) values (%s,%s,%s,'h')",
                (uid, update, body),
            )
            db.execute(
                "insert into embedding (chunk_uid, model_revision, vector)"
                " values (%s,%s,%s::halfvec)",
                (uid, REVISION, str(unit(axis))),
            )

        def embed(queries: Sequence[str]) -> list[list[float]]:
            return [unit(2) for _ in queries]  # the query vector points at the third update

        hits = search(db, "database cloud provider", embed, k=3)
        assert hits[0].body == "database latency from the cloud provider" and len(hits) == 3
        assert hits[0].service == "Beta"
        later = search(
            db, "database cloud provider", embed, k=3, since=datetime(2025, 2, 1, tzinfo=UTC)
        )
        assert {h.service for h in later} == {"Acme", "Beta"} and len(later) == 2
        only = search(db, "database cloud provider", embed, k=3, service="acme")
        assert {h.service for h in only} == {"Acme"}
