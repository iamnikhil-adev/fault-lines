"""Job queue against a real database; needs TEST_DATABASE_URL (migrated scratch database)."""

import os
import subprocess
import sys
import textwrap
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from analysis import jobs

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


@pytest.fixture
def db() -> Iterator[psycopg.Connection[Any]]:
    assert "scratch" in URL, "refusing to write to a non-scratch database"
    with psycopg.connect(URL, autocommit=True) as connection:
        connection.execute("truncate job")
        yield connection


def row(db: psycopg.Connection[Any]) -> Any:
    return db.execute("select status, attempts, last_error from job").fetchone()


def test_killed_worker_job_is_reclaimed_after_its_lease(db: psycopg.Connection[Any]) -> None:
    jobs.enqueue(db, "t", [{"n": 1}])
    script = textwrap.dedent(
        f"""
        import time, psycopg
        from analysis import jobs
        with psycopg.connect({URL!r}, autocommit=True) as c:
            assert jobs.claim(c, "t", lease=2)
            print("claimed", flush=True)
            time.sleep(60)
        """
    )
    worker = subprocess.Popen(
        [sys.executable, "-c", script],
        cwd=Path(__file__).parents[1],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert worker.stdout and worker.stdout.readline().strip() == "claimed"
    finally:
        worker.kill()
        worker.wait()
    assert jobs.claim(db, "t") is None  # lease still held by the dead worker
    time.sleep(2.5)
    again = jobs.claim(db, "t")
    assert again and again.attempts == 2 and again.payload == {"n": 1}
    stale = jobs.Job(again.id, "t", {}, 1)
    assert not jobs.finish(db, stale) and not jobs.heartbeat(db, stale)
    assert jobs.finish(db, again) and row(db)[0] == "done"


def test_two_workers_never_hold_the_same_job(db: psycopg.Connection[Any]) -> None:
    jobs.enqueue(db, "t", [1, 2])
    with psycopg.connect(URL, autocommit=True) as other:
        first, second = jobs.claim(db, "t"), jobs.claim(other, "t")
        assert first and second and first.id != second.id
        assert jobs.claim(db, "t") is None


def test_failing_job_is_retried_three_times_then_parked(db: psycopg.Connection[Any]) -> None:
    jobs.enqueue(db, "t", [1])

    def boom(_: psycopg.Connection[Any], __: Any) -> None:
        raise RuntimeError("nope")

    for attempt in range(1, 5):
        assert jobs.work(URL, "t", boom) == 0
        assert row(db)[:2] == ("queued" if attempt < 4 else "failed", attempt)
        db.execute("update job set run_after = now()")  # skip the backoff wait
    assert row(db)[2] == "RuntimeError: nope"
    assert jobs.claim(db, "t") is None


def test_job_that_keeps_losing_its_worker_is_parked(db: psycopg.Connection[Any]) -> None:
    jobs.enqueue(db, "t", [1])
    for _ in range(4):
        assert jobs.claim(db, "t", lease=0)
        time.sleep(0.01)
    assert jobs.claim(db, "t") is None
    assert row(db) == ("failed", 4, "lease expired")


def test_work_completes_jobs_and_status_counts_them(db: psycopg.Connection[Any]) -> None:
    jobs.enqueue(db, "t", [1, 2, 3])
    seen: list[int] = []
    assert jobs.work(URL, "t", lambda _, payload: seen.append(payload)) == 3
    assert seen == [1, 2, 3]
    assert jobs.status(db) == [("t", "done", 3)]
