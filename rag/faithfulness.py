"""H9 sample (step 5.4): answer a seeded draw of eval-set questions and write each answer with the
full text of its retrieved sources, so the builder can mark every claim as supported or not.

Draws 5 questions of each kind from docs/eval/rag-eval-draft.jsonl; no cache, so every answer is
fresh. Needs the VM database, `ollama serve` and the `ml` group (question embedding).
Usage: python -m rag.faithfulness [N_PER_KIND]   -> docs/eval/faithfulness-1.jsonl
"""

import json
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

import psycopg

from analysis.extract import ollama_chat
from collector.load import DEFAULT_URL
from rag.answer import answer
from rag.embed import Embedder
from rag.run_eval import DRAFT
from rag.search import search

OUT = Path(
    "docs/eval/faithfulness-rag-1.jsonl"
)  # separate from the curated faithfulness-1.jsonl marks
SEED = 20261209


def draw(rows: list[dict[str, object]], per_kind: int) -> list[dict[str, object]]:
    by_kind: dict[object, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        by_kind[row["kind"]].append(row)
    rng = random.Random(SEED)
    return [r for kind in sorted(by_kind, key=str) for r in rng.sample(by_kind[kind], per_kind)]


def main() -> None:
    per_kind = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    rows = [json.loads(line) for line in DRAFT.read_text(encoding="utf-8").splitlines() if line]
    embed = Embedder()
    with (
        psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection,
        OUT.open("w", encoding="utf-8", newline="\n") as out,
    ):
        for row in draw(rows, per_kind):
            hits = search(connection, str(row["question"]), embed, k=5)
            result = answer(str(row["question"]), hits, ollama_chat)
            record = {
                "id": row["id"],
                "kind": row["kind"],
                "question": row["question"],
                "answer": result.text,
                "abstained": result.abstained,
                "cited": [int(s["n"]) for s in result.sources],
                "sources": [
                    {
                        "n": i + 1,
                        "service": h.service,
                        "title": h.title,
                        "posted_at": h.posted_at.isoformat(),
                        "body": h.body,
                    }
                    for i, h in enumerate(hits)
                ],
                "faithful": None,  # builder: true / false / "partly", plus a note
                "note": "",
            }
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(row["id"], "abstained" if result.abstained else f"cites {record['cited']}")


if __name__ == "__main__":
    main()
