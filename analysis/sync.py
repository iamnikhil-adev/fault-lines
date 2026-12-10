"""`make sync`: pull the live raw rows from Neon into the VM, run the later stages, write a release.

Pull is by change_seq with a 100-row overlap and an idempotent upsert; deletes are never
mirrored (PLAN 5). Usage: python -m analysis.sync  (NEON_READONLY_URL, DATABASE_URL)
"""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import psycopg

from collector.load import DEFAULT_URL
from collector.probe_candidates import ROOT

OVERLAP = 100
BATCH = 1000
Connection = psycopg.Connection[Any]

SERVICE = (
    "insert into service (slug, name, category, role, platform, status_url, included_at,"
    " source_status) values (%s, %s, %s, %s, %s, %s, %s, %s) on conflict (slug) do nothing"
)
INCIDENT_COLUMNS = (
    "uid, service_slug, external_id, title, impact_raw, impact, created_at, resolved_at,"
    " backfilled, ingest_mode, first_seen_at, available_at, content_hash, change_seq"
)
UPDATE_COLUMNS = (
    "uid, incident_uid, external_id, status, body, created_at, first_seen_at, available_at,"
    " content_hash, change_seq"
)


def upsert(table: str, columns: str) -> str:
    names = [c.strip() for c in columns.split(",")]
    assign = ", ".join(f"{n} = excluded.{n}" for n in names if n not in ("uid", "first_seen_at"))
    marks = ", ".join(["%s"] * len(names))
    return (
        f"insert into {table} ({columns}) values ({marks}) on conflict (uid) do update set"
        f" {assign} where {table}.content_hash is distinct from excluded.content_hash"
    )


def cursor_of(vm: Connection, table: str) -> int:
    row = vm.execute("select last_change_seq from sync_cursor where table_name = %s", (table,))
    found = row.fetchone()
    return int(found[0]) if found else 0


def pull_table(neon: Connection, vm: Connection, table: str, columns: str) -> int:
    """Copy rows whose change_seq passed the cursor (minus the overlap); returns rows read."""
    position, seen = max(cursor_of(vm, table) - OVERLAP, 0), 0
    while True:
        rows = neon.execute(
            f"select {columns} from {table} where change_seq > %s order by change_seq limit %s",
            (position, BATCH),
        ).fetchall()
        if not rows:
            break
        position = max(r[-1] for r in rows)
        with vm.transaction():
            vm.cursor().executemany(upsert(table, columns), rows)
            vm.execute(
                "insert into sync_cursor (table_name, last_change_seq) values (%s, %s)"
                " on conflict (table_name) do update set last_change_seq ="
                " greatest(sync_cursor.last_change_seq, excluded.last_change_seq)",
                (table, position),
            )
        seen += len(rows)
    return seen


def pull(neon: Connection, vm: Connection) -> dict[str, int]:
    services = neon.execute(
        "select slug, name, category, role, platform, status_url, included_at, source_status"
        " from service"
    ).fetchall()
    with vm.transaction():
        vm.cursor().executemany(SERVICE, services)
    counts = {
        "incident": pull_table(neon, vm, "incident", INCIDENT_COLUMNS),
        "incident_update": pull_table(neon, vm, "incident_update", UPDATE_COLUMNS),
    }
    components = neon.execute("select incident_uid, name from incident_component").fetchall()
    with vm.transaction():
        vm.cursor().executemany(
            "insert into incident_component (incident_uid, name) values (%s, %s)"
            " on conflict do nothing",
            components,
        )
    return counts


def later_stage(name: str) -> Callable[[Connection], str]:
    def run(_: Connection) -> str:
        return f"{name}: not implemented yet (later step)"

    return run


def publish_stage(vm: Connection) -> str:
    from analysis.publish import stage

    return stage(vm)


def analysis_stage(vm: Connection) -> str:
    from analysis.score_open import stage  # torch only when the stage runs

    return stage(vm)


# placeholders, each filled in by the step named
STAGES: dict[str, Callable[[Connection], str]] = {
    "extract (3.6)": later_stage("extract"),
    "embed (5.1)": later_stage("embed"),
    "analysis (4.6)": analysis_stage,
    "publish (4.7)": publish_stage,
}


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def write_release(vm: Connection, cutoff: datetime) -> str:
    """Written last, so a half-finished sync never looks like a release (PLAN 11.2)."""
    release_id = datetime.now(UTC).strftime("sync-%Y%m%dT%H%M%SZ")
    vm.execute(
        "insert into release (release_id, data_cutoff, git_commit) values (%s, %s, %s)",
        (release_id, cutoff, git_commit()),
    )
    return release_id


def publish_release(vm: Connection, neon_write: Connection, release_id: str) -> None:
    """Copy the release row to Neon, where the Worker reads it."""
    row = vm.execute(
        "select release_id, created_at, data_cutoff, git_commit from release where release_id = %s",
        (release_id,),
    ).fetchone()
    assert row is not None
    neon_write.execute(
        "insert into release (release_id, created_at, data_cutoff, git_commit)"
        " values (%s, %s, %s, %s) on conflict do nothing",
        row,
    )


def run(neon: Connection, vm: Connection) -> dict[str, Any]:
    counts = pull(neon, vm)
    notes = [stage(vm) for stage in STAGES.values()]
    row = vm.execute("select coalesce(max(first_seen_at), now()) from incident").fetchone()
    assert row is not None
    return {"pulled": counts, "stages": notes, "release": write_release(vm, row[0])}


def main() -> None:
    neon_url = os.environ.get("NEON_READONLY_URL")
    if not neon_url:
        sys.exit("NEON_READONLY_URL is not set")
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    with (
        psycopg.connect(neon_url, autocommit=True) as neon,
        psycopg.connect(url, autocommit=True) as vm,
    ):
        result = run(neon, vm)
        if write_url := os.environ.get("NEON_COLLECTOR_URL"):
            with psycopg.connect(write_url, autocommit=True) as neon_write:
                publish_release(vm, neon_write, result["release"])
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
