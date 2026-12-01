"""Hybrid retrieval (PLAN 9): Postgres full text plus pgvector, fused with reciprocal rank fusion.

Both searches honour the same filters (dates, service), so the UI date filter applies to the
whole result. The query embedding comes from the same model as the chunks (rag/embed.py).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg

from rag.embed import REVISION

RRF_K = 60
CANDIDATES = 50

FILTERS = """
  and (%(since)s::timestamptz is null or u.created_at >= %(since)s)
  and (%(until)s::timestamptz is null or u.created_at < %(until)s)
  and (%(service)s::text is null or i.service_slug = %(service)s)
"""
FULL_TEXT = (
    "select c.uid::text from chunk c join incident_update u on u.uid = c.update_uid"
    " join incident i on i.uid = u.incident_uid"
    " where c.tsv @@ websearch_to_tsquery('english', %(query)s)"
    + FILTERS
    + " order by ts_rank_cd(c.tsv, websearch_to_tsquery('english', %(query)s)) desc, c.uid"
    + " limit %(n)s"
)
VECTOR = (
    "select c.uid::text from embedding e join chunk c on c.uid = e.chunk_uid"
    " join incident_update u on u.uid = c.update_uid join incident i on i.uid = u.incident_uid"
    " where e.model_revision = %(revision)s"
    + FILTERS
    + " order by e.vector <=> %(vector)s::halfvec, c.uid limit %(n)s"
)
DETAILS = (
    "select c.uid::text, u.uid::text, i.uid::text, s.name, i.title, u.status, u.created_at, c.body"
    " from chunk c join incident_update u on u.uid = c.update_uid"
    " join incident i on i.uid = u.incident_uid join service s on s.slug = i.service_slug"
    " where c.uid = any(%s)"
)


@dataclass(frozen=True)
class Hit:
    chunk_uid: str
    update_uid: str
    incident_uid: str
    service: str
    title: str
    status: str
    posted_at: datetime
    body: str
    score: float


def or_query(question: str) -> str:
    """A question as an OR of its words: websearch_to_tsquery would otherwise AND them all, and
    a natural-language question never matches one update on every word."""
    words = [w for w in "".join(c if c.isalnum() else " " for c in question).split() if len(w) > 2]
    return " or ".join(words)


def fuse(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: each list adds 1 / (k + rank) to every id it contains."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, uid in enumerate(ranking, start=1):
            scores[uid] = scores.get(uid, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def search(
    connection: psycopg.Connection[Any],
    query: str,
    embed: Callable[[Sequence[str]], list[list[float]]],
    k: int = 5,
    since: datetime | None = None,
    until: datetime | None = None,
    service: str | None = None,
) -> list[Hit]:
    filters = {"since": since, "until": until, "service": service, "n": CANDIDATES}
    text_ids = [r[0] for r in connection.execute(FULL_TEXT, {**filters, "query": or_query(query)})]
    vector = str(embed([query])[0])
    vector_ids = [
        r[0]
        for r in connection.execute(VECTOR, {**filters, "revision": REVISION, "vector": vector})
    ]
    top = fuse([text_ids, vector_ids])[:k]
    rows = {r[0]: r for r in connection.execute(DETAILS, ([uid for uid, _ in top],)).fetchall()}
    return [
        Hit(row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], score)
        for uid, score in top
        for row in [rows[uid]]
    ]
