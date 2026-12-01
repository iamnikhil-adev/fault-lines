"""bge-small embeddings through the job queue (PLAN 8.3, 9). Needs the `ml` dependency group.

One model everywhere: BAAI/bge-small-en-v1.5 (MIT), pinned revision, CLS pooling, L2-normalised,
384 dimensions, stored as halfvec in `embedding` keyed by (chunk, model revision).
"""

from collections.abc import Callable, Sequence
from typing import Any

import psycopg

from analysis import jobs

MODEL = "BAAI/bge-small-en-v1.5"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
MAX_TOKENS = 512
JOB_KIND = "embed"
JOB_CHUNKS = 128  # chunks per job

Embed = Callable[[Sequence[str]], list[list[float]]]


class Embedder:
    """Loads the model on first use; batches texts and returns normalised vectors."""

    def __init__(self, device: str = "cuda", batch: int = 64) -> None:
        self.device, self.batch = device, batch
        self._model: Any = None
        self._tokenizer: Any = None
        self._torch: Any = None

    def _load(self) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
        model = AutoModel.from_pretrained(MODEL, revision=REVISION)
        self._model = model.to(self.device).half() if self.device == "cuda" else model
        self._model.eval()
        self._torch = torch

    def __call__(self, texts: Sequence[str]) -> list[list[float]]:
        if self._model is None:
            self._load()
        torch = self._torch
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch):
            encoded = self._tokenizer(
                list(texts[start : start + self.batch]),
                padding=True,
                truncation=True,
                max_length=MAX_TOKENS,
                return_tensors="pt",
            ).to(self.device)
            with torch.no_grad():
                cls = self._model(**encoded).last_hidden_state[:, 0].float()
            vectors += torch.nn.functional.normalize(cls, dim=1).cpu().tolist()
        return vectors


def enqueue_missing(connection: psycopg.Connection[Any]) -> int:
    """Queue jobs for chunks without an embedding of this model revision; returns chunks queued.

    Does nothing while embed jobs are still waiting or running, so a rerun never double-queues.
    """
    active = connection.execute(
        "select count(*) from job where kind = %s and status in ('queued', 'running')",
        (JOB_KIND,),
    ).fetchone()
    if active is not None and active[0]:
        return 0
    rows = connection.execute(
        "select c.uid::text from chunk c where not exists"
        " (select 1 from embedding e where e.chunk_uid = c.uid and e.model_revision = %s)"
        " order by c.uid",
        (REVISION,),
    ).fetchall()
    uids = [r[0] for r in rows]
    payloads = [{"chunks": uids[i : i + JOB_CHUNKS]} for i in range(0, len(uids), JOB_CHUNKS)]
    jobs.enqueue(connection, JOB_KIND, payloads)
    return len(uids)


def handler(embed: Embed) -> Callable[[psycopg.Connection[Any], Any], None]:
    def run(connection: psycopg.Connection[Any], payload: Any) -> None:
        uids: list[str] = payload["chunks"]
        rows = connection.execute(
            "select uid::text, body from chunk where uid = any(%s) order by uid", (uids,)
        ).fetchall()
        vectors = embed([body for _, body in rows])
        records = [
            (uid, REVISION, str(vector)) for (uid, _), vector in zip(rows, vectors, strict=True)
        ]
        with connection.transaction():
            connection.cursor().executemany(
                "insert into embedding (chunk_uid, model_revision, vector)"
                " values (%s, %s, %s::halfvec) on conflict do nothing",
                records,
            )

    return run
