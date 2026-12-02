"""Write worker/test/fixtures/aft_trees.json: an exported synthetic AFT model plus 60 rows with
the reference margins, for the Worker parity test (PLAN step 4.6). Run from the repo root:
`uv run python -m scripts.make_tree_fixture`.
"""

import json
from pathlib import Path

import numpy as np

from analysis import models
from analysis.export_trees import export, margin
from analysis.synthetic import synthetic

OUT = Path("worker/test/fixtures/aft_trees.json")


def main() -> None:
    booster = models.train_aft(synthetic(600, 1), synthetic(150, 2), rounds=60)
    model = export(booster)
    x = models.matrix(synthetic(60, 9))
    rows = [[None if np.isnan(v) else float(v) for v in r] for r in x]
    cases = [{"row": row, "margin": margin(model, row)} for row in rows]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"model": model, "cases": cases}, separators=(",", ":")) + "\n")
    print(len(model["trees"]), "trees,", len(cases), "cases ->", OUT)


if __name__ == "__main__":
    main()
