"""Step 2.6 (part): put the tracked services into Neon's `service` table.

`incident.service_slug` is a foreign key to `service`, so until these rows exist every flush from
the Worker is rejected and rolled back, heartbeat row included. Idempotent: run it whenever
worker/src/services.json changes. Uses the collector role, which may insert and update `service`.

Usage: uv run --locked --env-file .env python infra/seed_neon_services.py   (NEON_COLLECTOR_URL)
"""

import json
import os
from pathlib import Path
from typing import Any

import psycopg

SERVICES = Path(__file__).resolve().parent.parent / "worker" / "src" / "services.json"
UPSERT = (
    "insert into service (slug, name, category, role, platform, status_url, included_at)"
    " values (%s, %s, %s, %s, 'statuspage', %s, now())"
    " on conflict (slug) do update set name = excluded.name, category = excluded.category,"
    " role = excluded.role, status_url = excluded.status_url"
)


def rows(services: list[dict[str, Any]]) -> list[tuple[str, str, str, str, str]]:
    return [(s["slug"], s["name"], s["category"], s["role"], s["url"]) for s in services]


def main() -> None:
    data = rows(json.loads(SERVICES.read_text(encoding="utf-8")))
    with psycopg.connect(os.environ["NEON_COLLECTOR_URL"]) as connection:
        connection.cursor().executemany(UPSERT, data)
        count = connection.execute("select count(*) from service").fetchone()
    print(f"upserted {len(data)} services; Neon now holds {count[0] if count else '?'}")


if __name__ == "__main__":
    main()
