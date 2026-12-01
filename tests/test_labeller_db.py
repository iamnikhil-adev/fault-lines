"""Keyword pass (no database) and the labelling API (needs TEST_DATABASE_URL)."""

import os
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from analysis.keywords import named_providers, prefilter
from tools.labeller.app import create_app, providers
from tools.labeller.g2 import keyword_pass, precision

URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.mark.parametrize(
    ("text", "poster", "expected"),
    [
        ("Errors in AWS us-east-1.", "acme", ["amazon-web-services"]),
        ("Cloudflare and Fastly are degraded", "acme", ["cloudflare", "fastly"]),
        ("GitHub Actions is degraded", "github", []),
        ("Our laws and awstats tools, sentry duty, stripes", "acme", []),
    ],
)
def test_named_providers(text: str, poster: str, expected: list[str]) -> None:
    assert named_providers(text, poster) == expected


def test_prefilter_also_flags_unnamed_outside_parties() -> None:
    assert prefilter("Our upstream provider is down", "acme")
    assert not prefilter("We are investigating elevated errors", "acme")


def test_queue_is_seeded_one_per_incident_and_precision_counts_named() -> None:
    rows = [(f"u{i}", f"i{i % 40}", "acme", "AWS errors") for i in range(80)]
    result = keyword_pass(rows)
    assert result["incidents_with_hit"] == 40 and len(result["queue"]) == 30
    assert len({int(u[1:]) % 40 for u in result["queue"]}) == 30
    assert result == keyword_pass(rows[::-1])
    queue = ["a", "b", "c", "d"]
    assert precision(queue, {"a": "fastly", "b": "none", "c": "unclear"}) == {
        "queued": 4,
        "labelled": 2,  # unclear and unlabelled items are left out
        "naming_a_provider": 1,
        "precision": 0.5,
    }


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_labelling_flow_validates_and_stores() -> None:
    assert "scratch" in URL, "refusing to write to a non-scratch database"
    uid = "00000000-0000-0000-0000-0000000000aa"
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("truncate label, service cascade")
        db.execute(
            "insert into service values ('acme','Acme','c','downstream','statuspage',"
            "'https://a.test', now())"
        )
        db.execute(
            "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
            " ingest_mode, first_seen_at, available_at, content_hash) values (%s,'acme','x','t',"
            "'minor',now(),'backfill',now(),now(),'h')",
            (uid,),
        )
        db.execute(
            "insert into incident_update (uid, incident_uid, external_id, status, body,"
            " created_at, first_seen_at, available_at, content_hash)"
            " values (%s,%s,'e','investigating','<b>AWS</b>',now(),now(),now(),'h')",
            (uid, uid),
        )
        queue: dict[str, Any] = {"split": "dev", "round": 0, "items": [uid]}
        client = TestClient(create_app(URL, queue, "t", providers()), base_url="http://127.0.0.1")
        assert client.get("/api/next").json()["item"]["body"] == "<b>AWS</b>"
        good = {"update_uid": uid, "upstream_named": "amazon-web-services"}
        for bad in (
            good | {"upstream_named": "nobody"},
            good | {"stated_start_at": "yesterday"},
            good | {"stated_start_at": "2025-13-01 00:00"},
            good | {"update_uid": "00000000-0000-0000-0000-0000000000bb"},
        ):
            assert client.post("/api/label", json=bad).status_code == 400
        assert client.get("/", headers={"host": "evil.test"}).status_code == 400
        assert client.get("/api/next?skip=" + uid).json()["item"]["update_uid"] == uid  # last one
        assert client.post("/api/label", content='{"a":1}').status_code == 422
        assert client.post("/api/label", json=good | {"upstream_named": "unclear"}).json() == {
            "saved": True
        }
        assert client.post("/api/label", json=good).json() == {"saved": True}
        assert client.get("/api/next").json() == {"total": 1, "left": 0, "item": None}
        assert db.execute("select split, round, fields_jsonb from label").fetchall() == [
            ("dev", 0, {"upstream_named": "amazon-web-services", "stated_start_at": None})
        ]
