"""Step 5.5: the live site's static keyword index and the draft curated answers (PLAN 9).

index: the last 6 months of cleared services, titles plus the first and last update, 300
characters each, personal names removed. curated: 20 questions answered by the local assistant
(needs `ollama serve`), for the builder to review; nothing here publishes anything.

Usage: python -m analysis.assistant_data index|curated OUT   (DATABASE_URL)
"""

import json
import os
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import psycopg

from analysis.research_snapshot import REVIEWS
from analysis.services_final import cleared_slugs
from rag.safety import redact_names

SNIPPET = 300
ROWS = (
    "select i.service_slug, i.created_at, i.title, f.body, l.body from incident i"
    " join lateral (select body from incident_update u where u.incident_uid = i.uid"
    "   order by u.created_at, u.uid limit 1) f on true"
    " join lateral (select body from incident_update u where u.incident_uid = i.uid"
    "   order by u.created_at desc, u.uid desc limit 1) l on true"
    " where i.created_at > now() - interval '183 days' and i.service_slug = any(%s)"
    " order by i.created_at desc, i.uid"
)


def snippet(text: str) -> str:
    # redact before cutting, so a name or address split by the cut cannot slip through
    return redact_names(" ".join(text.split()))[:SNIPPET]


def entries(rows: Iterable[tuple[Any, ...]]) -> list[dict[str, str]]:
    out = []
    for service, created, title, first, last in rows:
        entry = {"s": service, "d": created.date().isoformat(), "t": snippet(title)}
        entry["first"] = snippet(first)
        if last != first:
            entry["last"] = snippet(last)
        out.append(entry)
    return out


def curated(connection: psycopg.Connection[Any]) -> list[dict[str, Any]]:
    from analysis.extract import ollama_chat
    from rag.answer import answer
    from rag.embed import Embedder
    from rag.search import search

    class NoCache:
        def get(self, key: str) -> str | None:
            return None

        def setex(self, key: str, seconds: int, value: str) -> None: ...

        def incr(self, key: str) -> None: ...

    lines = Path("docs/eval/rag-eval-verified.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [q for q in map(json.loads, lines) if q["gold_updates"]]
    embed = Embedder()
    out: list[dict[str, Any]] = []
    for item in questions:
        hits = search(connection, item["question"], embed)
        result = answer(item["question"], hits, ollama_chat, NoCache(), "curated", {})
        if not result.abstained:
            out.append(
                {
                    "question": item["question"],
                    "answer": redact_names(result.text),
                    "sources": [{**s, "title": redact_names(s["title"])} for s in result.sources],
                    "reviewed": False,
                }
            )
        if len(out) == 20:
            break
    return out


def main() -> None:
    kind, out = sys.argv[1], Path(sys.argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        if kind == "index":
            data: Any = entries(connection.execute(ROWS, (sorted(cleared_slugs(*REVIEWS)),)))
        elif kind == "curated":
            data = curated(connection)
        else:
            sys.exit(f"unknown kind {kind}")
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(len(data), "entries,", out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
