"""The service_stats view must give the same figures as analysis.service_stats.compute.
Needs TEST_DATABASE_URL (all migrations), named *scratch*."""

import os
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from analysis.service_stats import compute

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

# service -> (days ago, impact, backfilled)
CASES = {
    "spike": [(400, "minor", False), (100, "minor", False)] + [(2, "major", False)] * 6,
    "young": [(40, "minor", False), (1, "minor", False)],
    "ignored": [(5, "none", False), (5, "minor", True), (3, "minor", False)],
}
SERVICE = (
    "insert into service (slug, name, category, role, platform, status_url, included_at)"
    " values (%s, %s, 'c', 'upstream', 'statuspage', 'https://x.test', now())"
)
INCIDENT = (
    "insert into incident (uid, service_slug, external_id, title, impact, created_at,"
    " backfilled, ingest_mode, first_seen_at, available_at, content_hash) values"
    " (gen_random_uuid(), %s, %s, 't', %s, %s, %s, 'live', now(), now(), 'h')"
)


def test_view_matches_python() -> None:
    assert "scratch" in URL, "refusing to touch a non-scratch database"
    now = datetime.now(UTC)
    rows = [
        (service, now - timedelta(days=days), impact, backfilled)
        for service, items in CASES.items()
        for days, impact, backfilled in items
    ]
    with psycopg.connect(URL) as db:
        db.execute("truncate service cascade")
        for service in CASES:
            db.execute(SERVICE, (service, service))
        for number, (service, created_at, impact, backfilled) in enumerate(rows):
            db.execute(INCIDENT, (service, str(number), impact, created_at, backfilled))
        db.execute("refresh materialized view service_stats")
        view = {
            r[0]: r[1:]
            for r in db.execute(
                "select service_slug, current_30d, mean_30d, unusual from service_stats"
            )
        }
        db.rollback()

    expected = compute(rows, now)
    assert view.keys() == expected.keys()
    for service, entry in expected.items():
        current, mean_30d, unusual = view[service]
        baseline = entry["baseline"]
        assert (current, unusual) == (entry["current_30d"], entry["unusual"]), service
        assert (mean_30d is None) == (baseline is None), service
        if baseline:
            assert mean_30d == pytest.approx(baseline["mean_30d"], abs=1e-3), service
    assert expected["spike"]["unusual"]
