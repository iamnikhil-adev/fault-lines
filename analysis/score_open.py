"""Step 4.6: score every open incident with the saved hazard net into duration_prediction.

Remaining minutes (p10/p50/p90) are conditional on how long the incident has already run.
Called by the sync "analysis" stage; needs the ml group and data/models/hazard.pt (make models).
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import psycopg

from analysis.dataset import Row, build
from analysis.remaining import remaining_quantiles

SAVED = Path("data/models/hazard.pt")
VERSION = "hazard-net-1"


def score(connection: psycopg.Connection[Any], saved: Path = SAVED) -> str:
    if not saved.exists():
        return f"analysis: {saved} missing, run make models"
    import torch

    from analysis import hazard
    from analysis.run_models import embeddings, tabular

    blob = torch.load(saved, weights_only=False)
    net = hazard.Hazard(blob["width"])
    net.load_state_dict(blob["state"])
    net.eval()
    now = datetime.now(UTC)
    rows: list[Row] = [r for r in build(connection, now) if not r.event and r.minutes < 14 * 1440]
    open_uids = {
        str(u)
        for (u,) in connection.execute(
            "select uid from incident where resolved_at is null and not backfilled"
        )
    }
    rows = [r for r in rows if r.incident_uid in open_uids]
    if not rows:
        return "analysis: no open incidents"
    x = np.hstack([tabular(rows, blob["fill"]), embeddings(connection, rows)])
    surv = hazard.survival(net, blob["scale"], x)
    written = 0
    for row, s in zip(rows, surv, strict=True):
        q = remaining_quantiles(s, row.minutes)
        if q is None:
            continue
        connection.execute(
            "insert into duration_prediction (incident_uid, model_version, p10_min, p50_min,"
            " p90_min, predicted_at) values (%s, %s, %s, %s, %s, %s) on conflict"
            " (incident_uid, model_version) do update set p10_min = excluded.p10_min,"
            " p50_min = excluded.p50_min, p90_min = excluded.p90_min,"
            " predicted_at = excluded.predicted_at",
            (row.incident_uid, VERSION, *q, now),
        )
        written += 1
    return f"analysis: {written} of {len(rows)} open incidents scored ({VERSION})"


def stage(connection: psycopg.Connection[Any]) -> str:
    return score(connection)
