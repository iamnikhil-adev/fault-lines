"""The weekly human review: sample 20 pre-labelled items, later compare the human labels to them.

`sample` writes data/labelling/weekly-N.json; the user labels it blind with
`make label QUEUE=weekly-N` (the tool never shows a pre-label). `report` records agreement and
the error rate in docs/results/weekly-N.json and weekly-log.jsonl, and halts the loop when the
rules in gates.py say so.
"""

import json
import random
from typing import Any

import psycopg

from analysis.learning import gates, state
from collector.probe_candidates import ROOT

Connection = psycopg.Connection[Any]
SIZE = 20
NAMED_SHARE = 10  # of the 20, up to this many where the pre-label names a provider
QUEUES = ROOT / "data" / "labelling"
RESULTS = ROOT / "docs" / "results"


def next_week() -> int:
    nums = [int(p.stem.split("-")[1]) for p in QUEUES.glob("weekly-*.json")]
    return max(nums, default=0) + 1


def queued() -> set[str]:
    return {u for p in QUEUES.glob("weekly-*.json") for u in json.loads(p.read_text())["items"]}


def sample(connection: Connection, week: int | None = None) -> str:
    """Up to 10 items the model said name a provider and the rest from the others, so misses of
    the `none` kind are measured too. Seeded by the week number."""
    week = week or next_week()
    taken = queued()
    rows = [
        (uid, named)
        for uid, named in connection.execute(
            "select p.update_uid::text, p.upstream_named from prelabel p"
            " where p.labelled_at > now() - interval '8 days'"
            " and not exists (select 1 from label l where l.update_uid = p.update_uid)"
            " order by p.update_uid"
        )
        if uid not in taken
    ]
    named = [u for u, n in rows if n not in gates.NOT_A_PROVIDER]
    other = [u for u, n in rows if n in gates.NOT_A_PROVIDER]
    rng = random.Random(week)
    rng.shuffle(named)
    rng.shuffle(other)
    chosen = named[:NAMED_SHARE]
    chosen += other[: SIZE - len(chosen)]
    chosen += named[NAMED_SHARE:][: SIZE - len(chosen)]
    if len(chosen) < SIZE:
        return f"only {len(chosen)} pre-labelled items this week; no queue written"
    path = QUEUES / f"weekly-{week}.json"
    path.write_text(
        json.dumps({"split": "weekly", "round": 1, "week": week, "items": sorted(chosen)}) + "\n"
    )
    state.log("weekly_sample", week=week)
    return f"wrote {path.name}: label it with `make label QUEUE=weekly-{week}`"


def report(
    connection: Connection, week: int, gate_now: float | None, gate_best: float | None
) -> str:
    items = json.loads((QUEUES / f"weekly-{week}.json").read_text())["items"]
    rows = connection.execute(
        "select l.fields_jsonb->>'upstream_named', p.upstream_named, p.provider, p.model"
        " from label l join prelabel p on p.update_uid = l.update_uid"
        " where l.split = 'weekly' and l.round = 1 and l.update_uid::text = any(%s)",
        (items,),
    ).fetchall()
    if len(rows) < len(items):
        return f"week {week}: {len(rows)} of {len(items)} labelled by the human; not scored yet"
    pairs = [(h, m) for h, m, _, _ in rows]
    error = gates.error_rate(pairs)
    result = {
        "week": week,
        "items": len(items),
        "unclear_left_out": sum(h == "unclear" for h, _ in pairs),
        "error_rate": error,
        "agreement": None if error is None else 1 - error,
        "named_recall": gates.named_recall(pairs),
        "by_provider": {
            f"{p}:{m}": sum(1 for *_, pp, mm in rows if (pp, mm) == (p, m)) for _, _, p, m in rows
        },
        "gate_recall": gate_now,
    }
    reason = gates.halt_reason(error, gate_now, gate_best)
    result["halted"] = reason
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"weekly-{week}.json").write_text(json.dumps(result, indent=2) + "\n")
    with (RESULTS / "weekly-log.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(result) + "\n")
    if reason:
        state.halt(reason)
    return json.dumps(result)
