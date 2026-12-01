"""The local assistant: python -m rag.ask "question"  (or no argument for an interactive prompt).

Needs: the VM database with chunks and embeddings, Redis on 127.0.0.1, `ollama serve`, and the
`ml` dependency group (it embeds the question on the GPU). Run through `make assistant`.
"""

import os
import sys
from datetime import UTC, datetime
from typing import cast

import psycopg
import redis

from analysis.extract import ollama_chat
from collector.load import DEFAULT_URL
from rag.answer import Cache, answer
from rag.embed import Embedder
from rag.search import search

REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")


def ask(question: str, since: str | None = None, until: str | None = None) -> None:
    def day(text: str | None) -> datetime | None:
        return datetime.fromisoformat(text).replace(tzinfo=UTC) if text else None

    with psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection:
        row = connection.execute("select release_id from release order by created_at desc limit 1")
        release = row.fetchone()
        hits = search(connection, question, EMBED, k=5, since=day(since), until=day(until))
    cache = cast(Cache, redis.Redis.from_url(REDIS_URL, decode_responses=True))
    filters = {"since": since, "until": until}
    result = answer(question, hits, ollama_chat, cache, release[0] if release else "none", filters)
    print(result.text)
    for source in result.sources:
        print(
            f"  [{source['n']}] {source['service']}: {source['title']} ({source['posted_at'][:10]})"
        )


EMBED = Embedder()

if __name__ == "__main__":
    if len(sys.argv) > 1:
        ask(" ".join(sys.argv[1:]))
    else:
        while question := input("question> ").strip():
            ask(question)
