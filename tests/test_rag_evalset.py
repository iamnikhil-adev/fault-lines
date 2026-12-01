import os
import random

import psycopg
import pytest

from rag import evalset

URL = os.environ.get("TEST_DATABASE_URL", "")


def test_unanswerable_questions_have_no_gold_and_fill_the_quota() -> None:
    rows = evalset.unanswerable(random.Random(1))
    assert len(rows) == evalset.COUNTS["unanswerable"]
    assert all(kind == "unanswerable" and gold == [] for kind, _, gold in rows)
    assert len({q for _, q, _ in rows}) > 5  # not one question repeated


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_generated_questions_point_at_real_updates() -> None:
    assert "scratch" in URL
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("truncate service cascade")
        db.execute(
            "insert into service values"
            " ('acme','Acme','c','downstream','statuspage','https://s.test',now())"
        )
        for n in range(1, 4):
            incident = f"00000000-0000-0000-0000-00000000010{n}"
            db.execute(
                "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
                " ingest_mode, first_seen_at, available_at, content_hash) values"
                " (%s,'acme',%s,%s,'minor','2025-03-01','backfill',now(),now(),'h')",
                (incident, f"x{n}", f"Elevated API errors, case {n}"),
            )
            for k in (1, 2):
                db.execute(
                    "insert into incident_update (uid, incident_uid, external_id, status, body,"
                    " created_at, first_seen_at, available_at, content_hash) values"
                    " (%s,%s,%s,'investigating',%s,'2025-03-01',now(),now(),'h')",
                    (
                        f"00000000-0000-0000-0000-0000000002{n}{k}",
                        incident,
                        f"u{k}",
                        "Cloudflare is having problems" if (n, k) == (1, 1) else "plain text",
                    ),
                )
        rows = evalset.generate(db)
        kinds = [r["kind"] for r in rows]
        assert kinds.count("title") + kinds.count("snippet") == 3
        assert kinds.count("upstream") == 1 and kinds.count("unanswerable") == 20
        known = {r[0] for r in db.execute("select uid::text from incident_update")}
        assert all(set(r["gold_updates"]) <= known for r in rows)
        assert len({r["id"] for r in rows}) == len(rows)
