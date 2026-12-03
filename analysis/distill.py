"""Step 3.6: the distillation set, labelled by the LLM through the job queue (PLAN 8.1).

All keyword-prefilter hits plus a random stratum of other updates, 5,000 to 10,000 in all. Updates
in the dev, stratum and sealed test sets are never included (the test set is known only by hashes
once drawn). The run refuses to start before step 3.2 has drawn those sets.

Usage: python -m analysis.distill select    pick the set, write the summary, enqueue the jobs
       python -m analysis.distill work      run queued extractions with the local model
Called by `make distill` and tests/test_distill.py.
"""

import csv
import functools
import hashlib
import json
import os
import random
import sys
from collections.abc import Collection, Iterable
from pathlib import Path
from typing import Any

import psycopg

from analysis import extract, jobs
from analysis.keywords import ALIASES, named_providers
from analysis.samples import HASHES, LABELLING
from collector.backfill import read_csv
from collector.load import DEFAULT_URL
from collector.probe_candidates import OUT as CANDIDATES
from collector.probe_candidates import ROOT

SEED = 20261203
MIN_TOTAL, MAX_TOTAL = 5_000, 10_000
MIN_STRATUM = 1_000  # others, so the classifier also sees what the prefilter would miss
PER_MINUTE = 145  # batched throughput at 4 parallel requests (docs/week1-gate.md); re-measure
GPU_HOURS_CAP = 60
KIND = "distill"
LABELLED = ("dev", "stratum", "test", "tune", "g2")  # every hand-labelled set stays out
OUT = ROOT / "docs" / "results" / "distill.json"
IDS = LABELLING / "distill.json"


def sha(uid: str) -> str:
    return hashlib.sha256(uid.encode()).hexdigest()


def select(
    rows: Iterable[tuple[str, bool]],
    exclude: Collection[str],
    test_hashes: Collection[str],
    seed: int = SEED,
) -> list[str]:
    """rows: (update_uid, is_keyword_hit). All hits (capped) plus a random stratum of others."""
    banned = set(exclude)
    hidden = set(test_hashes)
    usable = [(uid, hit) for uid, hit in rows if uid not in banned and sha(uid) not in hidden]
    hits = sorted(uid for uid, hit in usable if hit)
    others = sorted(uid for uid, hit in usable if not hit)
    rng = random.Random(seed)
    rng.shuffle(hits)
    rng.shuffle(others)
    stratum = min(max(MIN_STRATUM, MIN_TOTAL - len(hits)), len(others))
    return sorted(hits[: MAX_TOTAL - stratum] + others[:stratum])


def gpu_hours(n: int, per_minute: float = PER_MINUTE) -> float:
    """The budget formula of PLAN 8.1: N divided by the measured batched throughput."""
    hours = n / per_minute / 60
    if hours > GPU_HOURS_CAP:
        raise ValueError(f"{n} updates need {hours:.1f} GPU-hours, over the {GPU_HOURS_CAP} cap")
    return hours


def excluded_ids() -> set[str]:
    for split in LABELLED:
        if not (LABELLING / f"{split}.json").exists():
            raise SystemExit(f"step 3.2 has not drawn the {split} set yet; no distillation run")
    return {
        uid
        for split in LABELLED
        for uid in json.loads((LABELLING / f"{split}.json").read_text())["items"]
    }


SERVICES = ROOT / "data" / "services.csv"
# The three clouds are loaded but still out of services.csv (terms not cleared); updates blame them
# constantly, so they must be offered or the model can only answer "unknown" (G4 v1: recall 23%).
CLOUDS = frozenset({"amazon-web-services", "microsoft-azure", "google-cloud"})


@functools.cache
def tracked_providers(path: str = str(SERVICES), candidates: Path = CANDIDATES) -> tuple[str, ...]:
    """Providers the model may name: the tracked services with aliases, the three clouds, and every
    upstream the labellers could pick (v4: G4 scores against those labels, and tune labels named
    Cloudflare, Stripe, PayPal and others the extractor could not output; PLAN 3.2 would call
    them `unknown`, a deviation recorded in docs/deviations.md)."""
    if not os.path.exists(path):
        raise SystemExit("data/services.csv is missing: run `make services` (step 2.1) first")
    with open(path, encoding="utf-8") as f:
        slugs = {row["slug"] for row in csv.DictReader(f)}
    base = [slug for slug in ALIASES if slug in slugs or slug in CLOUDS]
    labelled = [r["slug"] for r in read_csv(candidates) if r["role"] == "upstream"]
    return tuple(dict.fromkeys([*base, *sorted(labelled)]))


def handler(connection: psycopg.Connection[Any], uid: Any) -> None:
    extract.extract_one(connection, str(uid), list(tracked_providers()), extract.ollama_chat)


def main() -> None:
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "work":
        print(jobs.work(url, KIND, handler), "jobs done")
        return
    if command != "select":
        raise SystemExit(__doc__)
    exclude = excluded_ids()
    test_hashes = set(HASHES.read_text().split()) if HASHES.exists() else set()
    with psycopg.connect(url) as connection:
        rows = connection.execute(
            "select u.uid::text, i.service_slug, u.body from incident_update u"
            " join incident i on i.uid = u.incident_uid where length(u.body) > 0"
        ).fetchall()
        frame = [(uid, bool(named_providers(body, slug))) for uid, slug, body in rows]
        chosen = select(frame, exclude, test_hashes)
        hours = gpu_hours(len(chosen))
        jobs.enqueue(connection, KIND, chosen)
        connection.commit()
    IDS.write_text(json.dumps({"split": "distill", "items": chosen}) + "\n")
    hit_ids = {uid for uid, hit in frame if hit}
    OUT.write_text(
        json.dumps(
            {
                "seed": SEED,
                "frame_updates": len(frame),
                "selected": len(chosen),
                "selected_keyword_hits": sum(uid in hit_ids for uid in chosen),
                "per_minute": PER_MINUTE,
                "gpu_hours": round(hours, 2),
                "gpu_hours_cap": GPU_HOURS_CAP,
            },
            indent=2,
        )
        + "\n"
    )
    print(OUT.read_text())


if __name__ == "__main__":
    main()
