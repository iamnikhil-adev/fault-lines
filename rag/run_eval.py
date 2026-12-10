"""Step 5.2 and 5.3: retrieval and answer figures on the drafted eval set.

The gold ids in docs/eval/rag-eval-verified.jsonl were checked by the builder with help from an
AI tool (H8). Measured: recall@5 of hybrid retrieval, abstention on answerable and unanswerable
questions, and the share of answers that cite a gold update (a proxy for citation validity; the
faithfulness sample is H9, also AI-assisted). Needs the ml group
and `ollama serve`. Writes docs/results/rag-recall.json. Usage: make rag-eval
"""

import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

import psycopg

from analysis.extract import ollama_chat
from collector.load import DEFAULT_URL
from rag.answer import answer
from rag.embed import Embedder
from rag.evalset import recall_at_5
from rag.search import search

DRAFT = Path("docs/eval/rag-eval-verified.jsonl")  # H8-checked set (docs/decisions.md 2026-12-10)
OUT = Path("docs/results/rag-recall.json")


def main() -> None:
    questions = [json.loads(line) for line in DRAFT.read_text(encoding="utf-8").splitlines()]
    embed = Embedder()
    by_kind: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for q in questions:
        by_kind[q["kind"]].append(q)
    gen: defaultdict[str, int] = defaultdict(int)
    with psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection:
        recall = {
            "all": recall_at_5(connection, questions, embed),
            **{
                k: recall_at_5(connection, qs, embed)
                for k, qs in by_kind.items()
                if k != "unanswerable"
            },
        }
        for q in questions:
            result = answer(
                q["question"], search(connection, q["question"], embed, k=5), ollama_chat
            )
            gold = set(q["gold_updates"])
            if gold:
                gen["answerable"] += 1
                if not result.abstained:
                    gen["answerable_answered"] += 1
                    gen["answers_citing_gold"] += any(s["update"] in gold for s in result.sources)
            else:
                gen["unanswerable"] += 1
                gen["unanswerable_abstained"] += result.abstained
    out = {"verified_by_builder": True, "recall_at_5": recall, "generation": dict(gen)}
    OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(OUT.read_text())


if __name__ == "__main__":
    main()
