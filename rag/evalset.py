"""Draft of the 100-question RAG evaluation set with gold update ids (PLAN 9, step 5.2).

60 historical questions (30 by incident title, 30 quoting the opening of the first update), 20
"was it upstream?" questions built from updates whose text names another provider, and 20
unanswerable ones (gold is
empty: untracked companies, dates before any history, off-topic). The agent drafts; the builder
verifies every row (H8) before any number is reported. Usage: python -m rag.evalset OUT.jsonl
"""

import json
import os
import random
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import psycopg

from analysis.keywords import ALIASES, named_providers
from collector.load import DEFAULT_URL
from rag.search import search

SEED = 20261203
COUNTS = {"title": 30, "snippet": 30, "upstream": 20, "unanswerable": 20}
UNTRACKED = [
    "Quillbase", "Hexaform Cloud", "NimbusPay", "Orbitrail", "Stonegrid", "Marlowe Mail",
    "Tessera DB", "Brightlane CI", "Kestrel Auth", "Lumenstack",
]  # fmt: skip
OFF_TOPIC = [
    "How do I bake sourdough bread?",
    "Who won the 2018 football world cup?",
    "What is the capital of Australia?",
    "Explain how photosynthesis works.",
    "What is the best way to learn the guitar?",
]
Row = tuple[str, str, list[str]]  # (kind, question, gold update ids)


def historical(connection: psycopg.Connection[Any], rng: random.Random) -> list[Row]:
    rows = connection.execute(
        "select i.uid::text, s.name, i.title, (array_agg(u.body order by u.created_at, u.uid))[1],"
        " array_agg(u.uid::text order by u.uid)"
        " from incident i join service s on s.slug = i.service_slug"
        " join incident_update u on u.incident_uid = i.uid"
        " where length(i.title) > 15 and i.title !~* 'scheduled|maintenance'"
        " group by 1, 2, 3 having count(*) >= 2 order by 1"
    ).fetchall()
    rng.shuffle(rows)
    out: list[Row] = []
    for n, (_, service, title, first, updates) in enumerate(
        rows[: COUNTS["title"] + COUNTS["snippet"]]
    ):
        if n < COUNTS["title"]:
            out.append(("title", f'What did {service} report about "{title}"?', updates))
        else:
            opening = " ".join(first.split()[:14])
            out.append(
                (
                    "snippet",
                    f'What did {service} say after it first reported: "{opening}"?',
                    updates,
                )
            )
    return out


def upstream(connection: psycopg.Connection[Any], rng: random.Random) -> list[Row]:
    names = {slug: slug.replace("-", " ").title() for slug in ALIASES}
    rows = connection.execute(
        "select u.uid::text, i.service_slug, s.name, i.title, u.body from incident_update u"
        " join incident i on i.uid = u.incident_uid join service s on s.slug = i.service_slug"
        " order by u.uid"
    ).fetchall()
    hits = [
        (uid, name, title, named_providers(body, slug)) for uid, slug, name, title, body in rows
    ]
    hits = [h for h in hits if h[3]]
    rng.shuffle(hits)
    return [
        ("upstream", f'Was {name}\'s incident "{title}" linked to {names[found[0]]}?', [uid])
        for uid, name, title, found in hits[: COUNTS["upstream"]]
    ]


def unanswerable(rng: random.Random) -> list[Row]:
    questions = [
        f"What did {rng.choice(UNTRACKED)} report about its outage in March 2019?" for _ in range(8)
    ]
    questions += [f"Which incident hit {rng.choice(UNTRACKED)} last week?" for _ in range(4)]
    questions += ["What outages did GitHub have in 1999?", "What happened at AWS in 2003?"]
    rest = COUNTS["unanswerable"] - len(questions)
    questions += [OFF_TOPIC[i % len(OFF_TOPIC)] for i in range(rest)]
    return [("unanswerable", q, []) for q in questions[: COUNTS["unanswerable"]]]


def generate(connection: psycopg.Connection[Any]) -> list[dict[str, Any]]:
    rng = random.Random(SEED)
    rows = historical(connection, rng) + upstream(connection, rng) + unanswerable(rng)
    return [
        {"id": f"q{n:03d}", "kind": kind, "question": question, "gold_updates": gold}
        for n, (kind, question, gold) in enumerate(rows, start=1)
    ]


def recall_at_5(
    connection: psycopg.Connection[Any],
    questions: Sequence[dict[str, Any]],
    embed: Callable[[Sequence[str]], list[list[float]]],
) -> dict[str, Any]:
    """Share of answerable questions with at least one gold update among the top 5 hits."""
    answerable = [q for q in questions if q["gold_updates"]]
    found = 0
    for q in answerable:
        hits = search(connection, q["question"], embed, k=5)
        found += bool({h.update_uid for h in hits} & set(q["gold_updates"]))
    return {
        "answerable": len(answerable),
        "found": found,
        "recall_at_5": found / max(len(answerable), 1),
    }


if __name__ == "__main__":
    out = Path(sys.argv[1])
    with psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection:
        rows = generate(connection)
    out.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    print(len(rows), "questions ->", out)
