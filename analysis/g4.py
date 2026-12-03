"""G4: does the local LLM recover the named upstream on at least 80% of dev-set positives?

A positive is a dev item whose hand label names a provider (not `none`, `unknown` or `unclear`).
Recovered means the model answered that same provider. Precision and the population-reweighted
figures are reported beside it (dev = 60 keyword hits + 40 others, drawn from a frame whose real
mix is in docs/results/samples.json). Called by `make g4` and tests/test_g4.py.

Usage: python -m analysis.g4 extract [split]   (run the model on a labelled queue, needs ollama)
       python -m analysis.g4 [score] [split]    (DATABASE_URL; split dev by default, round 1)
"""

import json
import os
import sys
from collections import Counter
from collections.abc import Sequence
from typing import Any

import psycopg

from analysis.extract import MODEL_REVISION, PROMPT_VERSION
from analysis.keywords import named_providers
from collector.load import DEFAULT_URL
from collector.probe_candidates import ROOT

THRESHOLD = 0.80
NOT_A_PROVIDER = ("none", "unknown", "unclear")
SAMPLES = ROOT / "docs" / "results" / "samples.json"
OUT = ROOT / "docs" / "results" / "g4.json"

Item = tuple[str, str, bool]  # (hand label, model answer, was a keyword hit)


def named(value: str) -> bool:
    return value not in NOT_A_PROVIDER


def score(items: Sequence[Item], population_hit_share: float | None = None) -> dict[str, Any]:
    """`population_hit_share` is the keyword-hit share of the whole corpus; with it the figures
    are also reweighted so hits and non-hits count as often as they do in the corpus."""
    judged = [i for i in items if i[0] != "unclear"]
    positives = [i for i in judged if named(i[0])]
    recovered = [i for i in positives if i[1] == i[0]]
    said = [i for i in judged if named(i[1])]
    right = [i for i in said if i[1] == i[0]]
    out: dict[str, Any] = {
        "items": len(items),
        "unclear_left_out": len(items) - len(judged),
        "positives": len(positives),
        "recovered": len(recovered),
        "recall": len(recovered) / len(positives) if positives else None,
        "model_named": len(said),
        "model_named_correctly": len(right),
        "precision": len(right) / len(said) if said else None,
        "wrong_provider": len([i for i in positives if named(i[1]) and i[1] != i[0]]),
        "missed_as": dict(Counter(i[1] for i in positives if i[1] != i[0] and not named(i[1]))),
    }
    out["pass"] = out["recall"] is not None and out["recall"] >= THRESHOLD
    if population_hit_share is not None and judged:
        n_hit = sum(i[2] for i in judged)
        n_other = len(judged) - n_hit
        w = {
            True: population_hit_share / max(n_hit, 1),
            False: (1 - population_hit_share) / max(n_other, 1),
        }

        def weighted(rows: Sequence[Item]) -> float:
            return sum(w[i[2]] for i in rows)

        out["reweighted_recall"] = weighted(recovered) / weighted(positives) if positives else None
        out["reweighted_precision"] = weighted(right) / weighted(said) if said else None
    return out


def extract_split(url: str, split: str) -> None:
    """Run the current prompt over a labelled queue (resumable: finished ones are skipped)."""
    from analysis.distill import tracked_providers
    from analysis.extract import extract_one, ollama_chat

    dev = json.loads((ROOT / "data" / "labelling" / f"{split}.json").read_text())["items"]
    providers = list(tracked_providers())
    with psycopg.connect(url, autocommit=True) as connection:
        for n, uid in enumerate(dev, 1):
            extract_one(connection, uid, providers, ollama_chat)
            if n % 20 == 0:
                print(n, "of", len(dev), flush=True)


def main() -> None:
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    split = sys.argv[2] if len(sys.argv) > 2 else "dev"
    if len(sys.argv) > 1 and sys.argv[1] == "extract":
        return extract_split(url, split)
    with psycopg.connect(url) as connection:
        rows = connection.execute(
            "select l.fields_jsonb->>'upstream_named', coalesce(e.upstream_named, 'missing'),"
            " i.service_slug, u.body"
            " from label l join incident_update u on u.uid = l.update_uid"
            " join incident i on i.uid = u.incident_uid"
            " left join extraction e on e.update_uid = l.update_uid"
            " and e.model_revision = %s and e.prompt_version = %s"
            " where l.split = %s and l.round = 1",
            (MODEL_REVISION, PROMPT_VERSION, split),
        ).fetchall()
    if not rows:
        raise SystemExit(f"no {split} labels (round 1) yet: label that set first (H7)")
    summary = json.loads(SAMPLES.read_text()) if SAMPLES.exists() else {}
    hits, total = summary.get("frame_keyword_hits"), summary.get("frame_updates")
    items = [(h, m, bool(named_providers(body, slug))) for h, m, slug, body in rows]
    result = score(items, hits / total if hits and total else None)
    result |= {"model_revision": MODEL_REVISION, "prompt_version": PROMPT_VERSION}
    out = OUT if split == "dev" else OUT.with_name(f"g4-{split}-{PROMPT_VERSION}.json")
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(out.read_text())


if __name__ == "__main__":
    main()
