"""Chunks for retrieval (PLAN 9): one chunk per incident update, long ones split with overlap.

The chunk text starts with the service, incident title and update status, so a search for a
service or a symptom finds the update. Chunk ids are deterministic, so re-running adds nothing.
"""

import hashlib
import uuid
from typing import Any

import psycopg

NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/fault-lines/chunk")
MAX_CHARS = 1500
OVERLAP = 200


def split(text: str) -> list[str]:
    """Pieces of at most MAX_CHARS, cut at whitespace where possible, overlapping by OVERLAP."""
    text = text.strip()
    if len(text) <= MAX_CHARS:
        return [text]
    pieces, start = [], 0
    while start < len(text):
        end = min(start + MAX_CHARS, len(text))
        if end < len(text):
            cut = text.rfind(" ", start + MAX_CHARS - 300, end)
            end = cut if cut > start else end
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return pieces


def chunk_text(service: str, title: str, status: str, body: str, index: int, total: int) -> str:
    part = f" (part {index + 1} of {total})" if total > 1 else ""
    return f"{service}: {title} [{status}]{part}\n{body}"


def chunk_uid(update_uid: str, index: int) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{update_uid}:{index}"))


def build_chunks(connection: psycopg.Connection[Any], batch: int = 2000) -> int:
    """Insert chunks for every update that has none yet; returns how many were added."""
    added = 0
    while True:
        rows = connection.execute(
            "select u.uid::text, s.name, i.title, u.status, u.body from incident_update u"
            " join incident i on i.uid = u.incident_uid join service s on s.slug = i.service_slug"
            " where not exists (select 1 from chunk c where c.update_uid = u.uid)"
            " order by u.uid limit %s",
            (batch,),
        ).fetchall()
        if not rows:
            return added
        records = []
        for uid, service, title, status, body in rows:
            pieces = split(body) if body.strip() else [""]
            for index, piece in enumerate(pieces):
                text = chunk_text(service, title, status, piece, index, len(pieces))
                digest = hashlib.sha256(text.encode()).hexdigest()
                records.append((chunk_uid(uid, index), uid, text, digest))
        with connection.transaction():
            connection.cursor().executemany(
                "insert into chunk (uid, update_uid, body, content_hash) values (%s, %s, %s, %s)"
                " on conflict (uid) do nothing",
                records,
            )
        added += len(records)
