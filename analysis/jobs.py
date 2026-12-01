"""Postgres job queue (PLAN 11.3): SKIP LOCKED claims, leases, heartbeats, retries, `failed`.

A job runs at least once; handlers must be idempotent. `python -m analysis.jobs status`.
"""

import os
import random
import sys
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from collector.load import DEFAULT_URL

LEASE_SECONDS = 600
HEARTBEAT_SECONDS = 60
MAX_RETRIES = 3  # after the first attempt
BACKOFF_SECONDS = 60

Connection = psycopg.Connection[Any]


@dataclass(frozen=True)
class Job:
    id: int
    kind: str
    payload: Any
    attempts: int  # this claim included; it identifies the claim


def enqueue(connection: Connection, kind: str, payloads: Iterable[Any]) -> None:
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany(
            "insert into job (kind, payload_jsonb) values (%s, %s)",
            [(kind, Jsonb(payload)) for payload in payloads],
        )


def claim(connection: Connection, kind: str, lease: float = LEASE_SECONDS) -> Job | None:
    """Take the oldest due job, including one whose worker stopped renewing its lease."""
    with connection.transaction():
        # a job that kept losing its worker has used up its attempts: park it
        connection.execute(
            "update job set status = 'failed', lease_until = null,"
            " last_error = coalesce(last_error, 'lease expired') where kind = %s"
            " and status = 'running' and lease_until < now() and attempts > %s",
            (kind, MAX_RETRIES),
        )
        row = connection.execute(
            "update job set status = 'running', attempts = attempts + 1,"
            " lease_until = now() + make_interval(secs => %(lease)s)"
            " where id = (select id from job where kind = %(kind)s and"
            "   ((status = 'queued' and run_after <= now())"
            "    or (status = 'running' and lease_until < now()))"
            "   order by id limit 1 for update skip locked)"
            " returning id, kind, payload_jsonb, attempts",
            {"kind": kind, "lease": lease},
        ).fetchone()
    return Job(*row) if row else None


# The `attempts` condition stops a worker that lost its lease from touching the new claim.
_MINE = " where id = %(id)s and attempts = %(attempts)s and status = 'running'"


def heartbeat(connection: Connection, job: Job, lease: float = LEASE_SECONDS) -> bool:
    cursor = connection.execute(
        "update job set lease_until = now() + make_interval(secs => %(lease)s)" + _MINE,
        {"id": job.id, "attempts": job.attempts, "lease": lease},
    )
    return cursor.rowcount == 1


def finish(connection: Connection, job: Job) -> bool:
    cursor = connection.execute(
        "update job set status = 'done', lease_until = null, last_error = null" + _MINE,
        {"id": job.id, "attempts": job.attempts},
    )
    return cursor.rowcount == 1


def fail(connection: Connection, job: Job, error: str) -> None:
    delay = BACKOFF_SECONDS * 2 ** (job.attempts - 1) * random.uniform(0.5, 1.5)
    connection.execute(
        "update job set status = case when attempts > %(retries)s then 'failed' else 'queued' end,"
        " lease_until = null, last_error = %(error)s,"
        " run_after = now() + make_interval(secs => %(delay)s)" + _MINE,
        {
            "id": job.id,
            "attempts": job.attempts,
            "retries": MAX_RETRIES,
            "error": error[:2000],
            "delay": delay,
        },
    )


def work(url: str, kind: str, handler: Callable[[Connection, Any], None]) -> int:
    """Run due jobs until none is left; returns the number completed."""
    done = 0
    with psycopg.connect(url, autocommit=True) as connection:
        while job := claim(connection, kind):
            stop = threading.Event()

            def beat(current: Job = job, stopped: threading.Event = stop) -> None:
                with psycopg.connect(url, autocommit=True) as side:
                    while not stopped.wait(HEARTBEAT_SECONDS):
                        heartbeat(side, current)

            thread = threading.Thread(target=beat, daemon=True)
            thread.start()
            try:
                handler(connection, job.payload)
            except Exception as error:  # recorded on the job; the queue carries on
                fail(connection, job, f"{type(error).__name__}: {error}")
            else:
                done += finish(connection, job)
            finally:
                stop.set()
                thread.join()
    return done


def status(connection: Connection) -> list[tuple[str, str, int]]:
    return connection.execute(
        "select kind, status, count(*) from job group by 1, 2 order by 1, 2"
    ).fetchall()


def main() -> None:
    if sys.argv[1:] != ["status"]:
        sys.exit("usage: python -m analysis.jobs status")
    with psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection:
        for kind, state, count in status(connection):
            print(f"{kind:20} {state:8} {count}")


if __name__ == "__main__":
    main()
