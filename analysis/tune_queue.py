"""Tune queue: 100 keyword-hit updates for tuning the extraction prompt (decisions.md).

Every keyword hit names a provider other than the poster, so drawing only from hits is the weighting
the stratum set (3 positives) lacked. Updates already queued in dev, stratum, test or g2 are left
out, read from the queue files' id lists only. Label tables are never read.

Usage: python -m analysis.tune_queue   (DATABASE_URL)
"""

import json
import os
import random
from collections.abc import Iterable

import psycopg

from analysis.keywords import named_providers
from analysis.samples import LABELLING, SEED
from collector.load import DEFAULT_URL

SIZE = 100
EXISTING = ("dev", "stratum", "test", "g2")


def draw_tune(
    rows: Iterable[tuple[str, bool]], exclude: Iterable[str], seed: int = SEED + 1
) -> list[str]:
    taken = set(exclude)
    hits = sorted(uid for uid, hit in rows if hit and uid not in taken)
    if len(hits) < SIZE:
        raise ValueError(f"only {len(hits)} keyword hits left for the tune set")
    random.Random(seed).shuffle(hits)
    return sorted(hits[:SIZE])


def main() -> None:
    queued = [
        uid
        for name in EXISTING
        for uid in json.loads((LABELLING / f"{name}.json").read_text())["items"]
    ]
    with psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection:
        rows = connection.execute(
            "select u.uid::text, i.service_slug, u.body from incident_update u"
            " join incident i on i.uid = u.incident_uid where length(u.body) > 0"
        ).fetchall()
    frame = [(uid, bool(named_providers(body, slug))) for uid, slug, body in rows]
    items = draw_tune(frame, queued)
    (LABELLING / "tune.json").write_text(
        json.dumps({"split": "tune", "round": 1, "items": items}, indent=1) + "\n"
    )
    print(f"tune: {len(items)} items; {sum(hit for _, hit in frame)} hits in frame")


if __name__ == "__main__":
    main()
