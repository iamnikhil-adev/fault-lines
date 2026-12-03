"""Step 4.5 runner: train the three duration models and write their metrics, wins and losses.

Usage (needs the ml group for the hazard net): `make models`. Reads incident, incident_update,
incident_component, chunk and embedding; writes docs/results-draft.md (the duration section only).
"""

import os
from pathlib import Path
from typing import Any

import numpy as np
import psycopg
from numpy.typing import NDArray

from analysis import models
from analysis.dataset import Row, build
from analysis.metrics import (
    censoring_rate,
    concordance,
    coverage_80,
    median_abs_log_error,
    split,
)
from collector.load import DEFAULT_URL

OUT = Path("docs/results-draft.md")
MARK = "## Duration models"
SAVED = Path("data/models/hazard.pt")  # served by analysis.score_open
SAVED = Path("data/models/hazard.pt")  # served by analysis.score_open
Results = dict[str, dict[str, dict[str, Any]]]


def embeddings(connection: psycopg.Connection[Any], rows: list[Row]) -> NDArray[np.float32]:
    """The first chunk's bge-small vector of each row's first update; zeros where missing."""
    found = {
        uid: np.array(vector, dtype=np.float32)
        for uid, vector in connection.execute(
            "select distinct on (c.update_uid) c.update_uid::text, e.vector::real[]"
            " from chunk c join embedding e on e.chunk_uid = c.uid order by c.update_uid, c.uid"
        )
    }
    return np.stack([found.get(r.update_uid, np.zeros(384, np.float32)) for r in rows])


def tabular(rows: list[Row], fill: dict[str, float]) -> NDArray[np.float32]:
    """models.matrix with NaN replaced by the training median plus a was-missing flag column."""
    x = models.matrix(rows)
    missing = np.isnan(x)
    for j, name in enumerate(models.COLUMNS):
        x[missing[:, j], j] = fill[name]
    return np.hstack([x, missing[:, :1]]).astype(np.float32)


def evaluate(rows: list[Row], q: NDArray[np.float64]) -> dict[str, Any]:
    minutes = np.array([r.minutes for r in rows])
    event = np.array([r.event for r in rows])
    return {
        "n": len(rows),
        "censoring": censoring_rate(rows),
        "c_index": concordance(minutes, event, q[:, 1]),
        "mae_log": median_abs_log_error(minutes, event, q[:, 1]),
        "coverage": coverage_80(minutes, event, q[:, 0], q[:, 2]),
    }


def provider_quantiles(train: list[Row], rows: list[Row]) -> NDArray[np.float64]:
    """10/50/90% of the service's observed training durations; pooled for unseen services."""
    observed = [r for r in train if r.event]
    pooled = np.array([r.minutes for r in observed])
    own = {s: np.array([r.minutes for r in observed if r.service == s]) for s in
           {r.service for r in observed}}  # fmt: skip
    return np.array([np.quantile(own.get(r.service, pooled), [0.1, 0.5, 0.9]) for r in rows])


def render(results: Results) -> str:
    lines = [MARK, "", "Split: train <=2023, validate 2024, test 2025 onward (PLAN 8.3).", ""]
    for part in ("valid", "test"):
        lines += [
            f"### {part}",
            "",
            "| model | n | censored | C-index | median abs log error | 80% coverage by bin |",
            "|---|---|---|---|---|---|",
        ]
        for name, by_part in results.items():
            m = by_part[part]
            bins = ", ".join(f"{b['coverage']:.2f}" for b in m["coverage"])
            lines.append(
                f"| {name} | {m['n']} | {m['censoring']:.1%} | {m['c_index']:.3f} |"
                f" {m['mae_log']:.3f} | {bins} |"
            )
        lines.append("")
    best = max(results, key=lambda n: results[n]["test"]["c_index"])
    lines.append(f"Highest test C-index: **{best}**. Every model is reported, including losses.")
    return "\n".join(lines) + "\n"


def main() -> None:
    import torch

    from analysis import hazard  # needs torch

    with psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection:
        cutoff = connection.execute("select max(available_at) from incident").fetchone()[0]  # type: ignore[index]
        train, valid, test = split(build(connection, cutoff))
        vectors = {
            name: embeddings(connection, part)
            for name, part in (("train", train), ("valid", valid), ("test", test))
        }
    aft = models.train_aft(train, valid)
    train_matrix = models.matrix(train)
    fill = {c: float(np.nanmedian(train_matrix[:, j])) for j, c in enumerate(models.COLUMNS)}

    def x_of(part: list[Row], name: str) -> NDArray[np.float32]:
        return np.hstack([tabular(part, fill), vectors[name]])

    def arrays(part: list[Row]) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
        return np.array([r.minutes for r in part]), np.array([r.event for r in part])

    net, scale = hazard.fit(
        x_of(train, "train"), *arrays(train), x_of(valid, "valid"), *arrays(valid)
    )
    results: Results = {"provider median": {}, "XGBoost AFT": {}, "hazard net": {}}
    for name, part in (("valid", valid), ("test", test)):
        results["provider median"][name] = evaluate(part, provider_quantiles(train, part))
        results["XGBoost AFT"][name] = evaluate(part, models.predict_quantiles(aft, part))
        surv = hazard.survival(net, scale, x_of(part, name))
        results["hazard net"][name] = evaluate(part, hazard.predict_quantiles(surv))
    text = render(results)
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    head, _, rest = old.partition(MARK)
    later = rest[rest.find("\n## ") + 1 :] if "\n## " in rest else ""  # keep later sections
    OUT.write_text(
        head.rstrip() + "\n\n" + text + ("\n" + later if later else ""), encoding="utf-8"
    )
    SAVED.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {"state": net.state_dict(), "scale": scale, "fill": fill, "width": net.net[0].in_features},
        SAVED,
    )
    print(text)


if __name__ == "__main__":
    main()
