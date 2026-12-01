"""Labelling tool v0 (step 1.5). Localhost only.

Usage: python -m tools.labeller.app g2 [--labeller me]   then open http://127.0.0.1:8321
The queue file data/labelling/<name>.json gives the split, round and update ids. The tool never
shows or exports stored labels, so sealed test labels stay sealed.
"""

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from collector.load import DEFAULT_URL
from collector.probe_candidates import OUT as CANDIDATES
from collector.probe_candidates import ROOT

PORT = 8321
PAGE = Path(__file__).with_name("index.html")
START = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")


class Label(BaseModel):
    update_uid: str
    upstream_named: str
    stated_start_at: str | None = None


def providers() -> list[dict[str, str]]:
    from collector.backfill import read_csv

    rows = [r for r in read_csv(CANDIDATES) if r["role"] == "upstream"]
    return sorted(({"slug": r["slug"], "name": r["name"]} for r in rows), key=lambda r: r["name"])


def create_app(
    database_url: str, queue: dict[str, Any], labeller: str, choices: list[dict[str, str]]
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # refuse DNS-rebinding requests that reach localhost under another host name
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    allowed = {c["slug"] for c in choices} | {"unknown", "none", "unclear"}
    items: list[str] = queue["items"]
    key = (labeller, queue["round"])

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(database_url, autocommit=True)

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PAGE.read_text(encoding="utf-8")

    @app.get("/api/providers")
    def list_providers() -> list[dict[str, str]]:
        return choices

    @app.get("/api/next")
    def next_item(skip: str = "") -> dict[str, Any]:
        with connect() as connection:
            done = {
                row[0]
                for row in connection.execute(
                    "select update_uid::text from label where labeller = %s and round = %s", key
                )
            }
            remaining = [uid for uid in items if uid not in done]
            progress = {"total": len(items), "left": len(remaining)}
            skipped = set(skip.split(","))  # skipped in this browser session; they come back later
            remaining = [u for u in remaining if u not in skipped] or remaining
            if not remaining:
                return progress | {"item": None}
            row = connection.execute(
                "select u.uid::text, s.name, u.created_at, u.status, u.body from incident_update u"
                " join incident i on i.uid = u.incident_uid"
                " join service s on s.slug = i.service_slug where u.uid = %s",
                (remaining[0],),
            ).fetchone()
        if row is None:
            raise HTTPException(500, f"queued update {remaining[0]} is not in the database")
        uid, poster, posted, status, body = row
        item = {"update_uid": uid, "poster": poster, "posted_at": posted.isoformat()}
        return progress | {"item": item | {"status": status, "body": body}}

    @app.post("/api/label")
    def save_label(label: Label) -> dict[str, bool]:
        if label.update_uid not in items:
            raise HTTPException(400, "not in this queue")
        if label.upstream_named not in allowed:
            raise HTTPException(400, "unknown provider value")
        start = label.stated_start_at or None
        if start:
            try:
                if not START.fullmatch(start):
                    raise ValueError
                datetime.strptime(start, "%Y-%m-%d %H:%M")
            except ValueError:
                raise HTTPException(400, "start must be YYYY-MM-DD HH:MM (UTC)") from None
        fields = {"upstream_named": label.upstream_named, "stated_start_at": start}
        with connect() as connection:
            connection.execute(
                "insert into label (update_uid, labeller, round, split, fields_jsonb)"
                " values (%s, %s, %s, %s, %s) on conflict (update_uid, labeller, round)"
                " do update set fields_jsonb = excluded.fields_jsonb, created_at = now()",
                (label.update_uid, *key, queue["split"], Jsonb(fields)),
            )
        return {"saved": True}

    return app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("queue")
    parser.add_argument("--labeller", default="builder")
    args = parser.parse_args()
    queue = json.loads((ROOT / "data" / "labelling" / f"{args.queue}.json").read_text())
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    app = create_app(url, queue, args.labeller, providers())
    uvicorn.run(app, host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
