"""Step 7.2: prospective duration test on incidents scored live and resolved since.

Each sync overwrites an open incident's prediction, so the row left is the last one made while it
was open; the actual remaining time is resolved_at - predicted_at. Reports the sample size, how
often the 80% interval (p10..p90) held the truth and the median absolute error of p50.
Usage: python -m analysis.prospective   (DATABASE_URL); writes docs/results/prospective.json
"""

import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import psycopg

from collector.load import DEFAULT_URL

OUT = Path("docs/results/prospective.json")
VERSION = "hazard-net-1"  # analysis.score_open.VERSION (that module needs torch)
QUERY = (
    "select p.p10_min, p.p50_min, p.p90_min,"
    " extract(epoch from i.resolved_at - p.predicted_at) / 60, p.predicted_at"
    " from duration_prediction p join incident i on i.uid = p.incident_uid"
    " where p.model_version = %s and i.resolved_at > p.predicted_at"
)


def summarise(rows: list[tuple[float, float, float, float]]) -> dict[str, Any]:
    """rows: (p10, p50, p90, actual remaining minutes)."""
    if not rows:
        return {"n": 0}
    p10, p50, p90, actual = (np.array(c, dtype=float) for c in zip(*rows, strict=True))
    return {
        "n": len(rows),
        "coverage_80": round(float(np.mean((actual >= p10) & (actual <= p90))), 3),
        "below_p10": round(float(np.mean(actual < p10)), 3),
        "above_p90": round(float(np.mean(actual > p90)), 3),
        "median_abs_error_p50_min": round(float(np.median(np.abs(actual - p50))), 1),
        "median_actual_min": round(float(np.median(actual)), 1),
    }


def main() -> None:
    with psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection:
        found = connection.execute(QUERY, (VERSION,)).fetchall()
    result = summarise([(float(a), float(b), float(c), float(d)) for a, b, c, d, _ in found])
    result["model_version"] = VERSION
    if found:
        result["predicted_from"] = min(r[4] for r in found).isoformat()
        result["predicted_to"] = max(r[4] for r in found).isoformat()
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
