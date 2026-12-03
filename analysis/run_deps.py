"""Step 4.2 runner: choose the window W by the AUC of provider-stated pairs on 2017-2023.

Stated pairs come from the extraction table (an update that names a tracked upstream, on a
downstream's incident). It refuses to run until extractions exist, so no window is chosen on
regex guesses. Prints the AUC table and writes docs/results/window.json; the choice is then
frozen by hand in docs/decisions.md. Usage: make window
"""

import json
import os
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from analysis.deps.events import busy_bins, cluster_events
from analysis.deps.pairs import choose_window, starts_by_service
from analysis.extract import PROMPT_VERSION
from analysis.fallback import fill
from analysis.g3 import read_database, roles_from_csv

OUT = Path("docs/results/window.json")
PERIOD_START = datetime(2017, 1, 2, tzinfo=UTC)  # a Monday
PERIOD_END = datetime(2024, 1, 1, tzinfo=UTC)
STATED = (
    "select e.upstream_named, i.service_slug, u.body from extraction e"
    " join incident_update u on u.uid = e.update_uid join incident i on i.uid = u.incident_uid"
    " where e.prompt_version = %s"
)


def stated_pairs(
    rows: Iterable[tuple[str, str]], upstreams: set[str], downstreams: set[str]
) -> set[tuple[str, str]]:
    """Pairs the text itself states, kept to the tested upstream and downstream sets."""
    return {(u, d) for u, d in rows if u in upstreams and d in downstreams and u != d}


def main() -> None:
    upstream, downstream = roles_from_csv(Path("data/services.csv"))
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        incidents, _ = read_database(connection, upstream + downstream)
        rows = [
            (fill(named, body, poster), poster)  # the G4 fallback: gazetteer fills the model's gaps
            for named, poster, body in connection.execute(STATED, (PROMPT_VERSION,)).fetchall()
        ]
    stated = stated_pairs(rows, set(upstream), set(downstream))
    if not stated:
        raise SystemExit("no stated pairs: run the extraction (steps 3.5 to 3.7) first")
    minutes = int(PERIOD_START.timestamp() // 60)
    weeks = (PERIOD_END - PERIOD_START).days // 7
    starts = starts_by_service(cluster_events(incidents), minutes, weeks)
    busy = busy_bins([i for i in incidents if i.service in set(upstream)])
    best, aucs = choose_window(starts, upstream, downstream, busy, minutes, weeks, stated)
    result = {"stated_pairs": len(stated), "auc_by_window": aucs, "best_window": best}
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
