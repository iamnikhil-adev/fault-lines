"""Step 1.5 / G2: keyword pass on the pilot data and a seeded queue of 30 hits for H3.

Usage: python -m tools.labeller.g2            write the queue and the keyword counts
       python -m tools.labeller.g2 --report   precision after H3 has labelled the queue
"""

import json
import os
import random
import sys
from collections.abc import Iterable
from typing import Any

import psycopg

from analysis.keywords import named_providers
from collector.load import DEFAULT_URL
from collector.probe_candidates import ROOT

SEED = 20261201
QUEUE_SIZE = 30
QUEUE = ROOT / "data" / "labelling" / "g2.json"
OUT = ROOT / "docs" / "results" / "g2.json"


def keyword_pass(rows: Iterable[tuple[str, str, str, str]]) -> dict[str, Any]:
    """rows: (update_uid, incident_uid, poster, body). One queued update per incident at most."""
    hits: dict[str, list[str]] = {}
    for update_uid, incident_uid, poster, body in rows:
        if named_providers(body, poster):
            hits.setdefault(incident_uid, []).append(update_uid)
    rng = random.Random(SEED)
    chosen = rng.sample(sorted(hits), min(QUEUE_SIZE, len(hits)))
    return {
        "incidents_with_hit": len(hits),
        "updates_with_hit": sum(map(len, hits.values())),
        "queue": [rng.choice(sorted(hits[incident])) for incident in chosen],
    }


def precision(queue: list[str], labels: dict[str, str]) -> dict[str, Any]:
    """A hit is correct when the human says it names a provider (not `none` or `unknown`).
    `unclear` and unlabelled items are left out of the denominator."""
    judged = [labels[uid] for uid in queue if labels.get(uid, "unclear") != "unclear"]
    correct = sum(value not in ("none", "unknown") for value in judged)
    return {
        "queued": len(queue),
        "labelled": len(judged),
        "naming_a_provider": correct,
        "precision": correct / len(judged) if judged else None,
    }


def main() -> None:
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    with psycopg.connect(url) as connection:
        if sys.argv[1:] == ["--report"]:
            queue = json.loads(QUEUE.read_text())["items"]
            labels: dict[str, str] = dict(
                connection.execute(
                    "select update_uid::text, fields_jsonb->>'upstream_named' from label"
                    " where round = 0"
                ).fetchall()
            )
            report = json.loads(OUT.read_text()) | {"manual_check": precision(queue, labels)}
            OUT.write_text(json.dumps(report, indent=2) + "\n")
            print(json.dumps(report, indent=2))
            return
        if QUEUE.exists():
            sys.exit(f"{QUEUE} exists; delete it first if nothing has been labelled")
        rows = connection.execute(
            "select u.uid::text, u.incident_uid::text, i.service_slug, u.body"
            " from incident_update u join incident i on i.uid = u.incident_uid"
        ).fetchall()
    result = keyword_pass(rows)
    QUEUE.parent.mkdir(parents=True, exist_ok=True)
    queue_file = {"split": "dev", "round": 0, "items": result.pop("queue")}
    QUEUE.write_text(json.dumps(queue_file, indent=2) + "\n")
    OUT.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result), f"\nqueued {len(queue_file['items'])} in {QUEUE}")


if __name__ == "__main__":
    main()
