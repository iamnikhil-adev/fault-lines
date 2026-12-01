"""Step 3.2: seeded dev, stratum and test samples for hand labelling (PLAN 8.1).

dev = 60 keyword hits + 40 others (prompt and model choice, G4); stratum = 100 non-hits (measures
what the keyword prefilter misses); test = 100 hits + 100 others, sealed: only SHA-256 hashes of
its ids are committed. The sets are disjoint, and updates already in the G2 check are left out.
The split between hits and others inside dev and test is the agent's choice (the plan says only
"oversampled keyword hits + random"); it is recorded in docs/decisions.md.

Usage: python -m analysis.samples   (DATABASE_URL)
"""

import hashlib
import json
import os
import random
from collections.abc import Iterable, Sequence

import psycopg

from analysis.keywords import named_providers
from collector.load import DEFAULT_URL
from collector.probe_candidates import ROOT

SEED = 20261202
PLAN = {"test": (100, 100), "dev": (60, 40), "stratum": (0, 100)}  # (hits, others)
LABELLING = ROOT / "data" / "labelling"
HASHES = ROOT / "data" / "test_ids.sha256"
SUMMARY = ROOT / "docs" / "results" / "samples.json"


def draw(
    rows: Iterable[tuple[str, bool]], exclude: Iterable[str] = (), seed: int = SEED
) -> dict[str, list[str]]:
    """rows: (update_uid, is_keyword_hit). Returns split -> uids; the sets never overlap."""
    taken = set(exclude)
    hits = sorted(uid for uid, hit in rows if hit and uid not in taken)
    others = sorted(uid for uid, hit in rows if not hit and uid not in taken)
    rng = random.Random(seed)
    rng.shuffle(hits)
    rng.shuffle(others)
    out: dict[str, list[str]] = {}
    for split, (n_hits, n_others) in PLAN.items():
        if len(hits) < n_hits or len(others) < n_others:
            raise ValueError(
                f"not enough updates for {split}: {len(hits)} hits, {len(others)} others"
            )
        out[split] = sorted(hits[:n_hits] + others[:n_others])
        hits, others = hits[n_hits:], others[n_others:]
    return out


def hashes(uids: Sequence[str]) -> list[str]:
    return sorted(hashlib.sha256(uid.encode()).hexdigest() for uid in uids)


def main() -> None:
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    with psycopg.connect(url) as connection:
        rows = connection.execute(
            "select u.uid::text, i.service_slug, u.body from incident_update u"
            " join incident i on i.uid = u.incident_uid where length(u.body) > 0"
        ).fetchall()
        done = [r[0] for r in connection.execute("select distinct update_uid::text from label")]
    frame = [(uid, bool(named_providers(body, slug))) for uid, slug, body in rows]
    sets = draw(frame, done)
    LABELLING.mkdir(parents=True, exist_ok=True)
    for split, uids in sets.items():
        (LABELLING / f"{split}.json").write_text(
            json.dumps({"split": split, "round": 1, "items": uids}, indent=1) + "\n"
        )
    HASHES.write_text("\n".join(hashes(sets["test"])) + "\n")
    SUMMARY.write_text(
        json.dumps(
            {
                "seed": SEED,
                "frame_updates": len(frame),
                "frame_keyword_hits": sum(hit for _, hit in frame),
                "excluded_already_labelled": len(done),
                "sizes": {split: len(uids) for split, uids in sets.items()},
            },
            indent=2,
        )
        + "\n"
    )
    print(SUMMARY.read_text())


if __name__ == "__main__":
    main()
