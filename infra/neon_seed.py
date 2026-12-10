"""Step 2.6: copy the last 12 months of incidents from the VM into Neon.

Insert-only: rows Neon already holds are never changed, so it is safe to run again.
Usage: make neon-seed [ARGS=--apply]   (DATABASE_URL, NEON_COLLECTOR_URL); without --apply it
counts what would be added and rolls back.
"""

import os
import sys
from typing import Any

import psycopg

from analysis.sync import INCIDENT_COLUMNS, UPDATE_COLUMNS
from collector.load import DEFAULT_URL

Connection = psycopg.Connection[Any]
WINDOW = "created_at >= now() - interval '12 months'"
INCIDENTS = f"select uid from incident where {WINDOW}"
PARENT_INCIDENT = "exists (select 1 from incident p where p.uid = s.incident_uid)"
# table -> (columns without change_seq, which Neon assigns itself; rows to copy; parent exists)
TABLES = {
    "incident": (
        INCIDENT_COLUMNS.replace(", change_seq", ""),
        WINDOW,
        "exists (select 1 from service p where p.slug = s.service_slug)",
    ),
    "incident_update": (
        UPDATE_COLUMNS.replace(", change_seq", ""),
        f"incident_uid in ({INCIDENTS})",
        PARENT_INCIDENT,
    ),
    "incident_component": ("incident_uid, name", f"incident_uid in ({INCIDENTS})", PARENT_INCIDENT),
}


def seed(vm: Connection, neon: Connection) -> dict[str, tuple[int, int]]:
    """Returns table -> (rows in the VM window, rows added). The caller commits."""
    counts = {}
    for table, (columns, where, parent) in TABLES.items():
        stage = f"seed_{table}"
        neon.execute(f"create temp table {stage} (like {table}) on commit drop")
        if table != "incident_component":
            # not null on the stage copy; the trigger fills it on the real table
            neon.execute(f"alter table {stage} alter column change_seq drop not null")
        with (
            vm.cursor().copy(
                f"copy (select {columns} from {table} where {where}) to stdout"
            ) as out,
            neon.cursor().copy(f"copy {stage} ({columns}) from stdin") as into,
        ):
            for block in out:
                into.write(block)
        row = neon.execute(f"select count(*) from {stage}").fetchone()
        added = neon.execute(
            f"insert into {table} ({columns}) select {columns} from {stage} s where {parent}"
            " on conflict do nothing"
        ).rowcount
        counts[table] = (int(row[0]) if row else 0, added)
    return counts


def main() -> None:
    apply = "--apply" in sys.argv
    with (
        psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as vm,
        psycopg.connect(os.environ["NEON_COLLECTOR_URL"]) as neon,
    ):
        for table, (sent, added) in seed(vm, neon).items():
            print(f"{table}: {sent} in the VM window, {added} added")
        size = neon.execute(
            "select pg_size_pretty(pg_database_size(current_database()))"
        ).fetchone()
        print(f"Neon database size: {size[0] if size else '?'}")
        if apply:
            neon.commit()
            print("committed")
        else:
            neon.rollback()
            print("dry run: nothing written (add --apply)")


if __name__ == "__main__":
    main()
