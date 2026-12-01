"""Queue and run embedding jobs on the GPU: python -m rag.run_embed"""

import os

import psycopg

from analysis.jobs import work
from collector.load import DEFAULT_URL
from rag.embed import JOB_KIND, Embedder, enqueue_missing, handler

url = os.environ.get("DATABASE_URL") or DEFAULT_URL
with psycopg.connect(url, autocommit=True) as connection:
    print(enqueue_missing(connection), "chunks queued")
print(work(url, JOB_KIND, handler(Embedder())), "jobs done")
