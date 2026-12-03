"""Step 4.3 runner: the dependency map at the frozen window (decisions.md: W = 60 minutes).

All-years map (2017-01-02 onward, one Benjamini-Hochberg run over every tested pair), a
2024-2026 check against provider-stated pairs, per-year descriptive maps and the calibration on
shifted real series. Edges that pass BH are written to `dependency_edge` under a release id.
Stated pairs are the v5 LLM answers with the G4 fallback (analysis/fallback.py), on the 10,000
update distillation set. G3 (the pooled signal test) failed, so this map is exploratory.

Usage: make map
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from analysis.deps.events import busy_bins, cluster_events
from analysis.deps.pairs import (
    Pair,
    auc_of_stated,
    benjamini_hochberg,
    calibration,
    run_pairs,
    starts_by_service,
)
from analysis.extract import PROMPT_VERSION
from analysis.fallback import fill
from analysis.g3 import read_database, roles_from_csv
from analysis.run_deps import STATED, stated_pairs

WINDOW = 60
METHOD = "weekshift-v1"
START = datetime(2017, 1, 2, tzinfo=UTC)  # a Monday
END = datetime(2026, 11, 30, tzinfo=UTC)  # a Monday, before the newest data
OUT = Path("docs/results/dependency_map.json")


def minutes(moment: datetime) -> int:
    return int(moment.timestamp() // 60)


def weeks_between(a: datetime, b: datetime) -> int:
    return (b - a).days // 7


def main() -> None:
    upstream, downstream = roles_from_csv(Path("data/services.csv"))
    release = "map-" + datetime.now(UTC).strftime("%Y%m%d")
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        incidents, _ = read_database(connection, upstream + downstream)
        rows = connection.execute(STATED, (PROMPT_VERSION,)).fetchall()
    stated = stated_pairs([(fill(n, b, p), p) for n, p, b in rows], set(upstream), set(downstream))
    events = cluster_events(incidents)
    busy = busy_bins([i for i in incidents if i.service in set(upstream)])

    def tested(start: datetime, end: datetime) -> list[Pair]:
        weeks = weeks_between(start, end)
        starts = starts_by_service(events, minutes(start), weeks)
        return run_pairs(starts, upstream, downstream, busy, minutes(start), weeks, WINDOW)

    allp = tested(START, END)
    rejected = benjamini_hochberg([p.p_value for p in allp])
    edges = [p for p, r in zip(allp, rejected, strict=True) if r]
    result: dict[str, object] = {
        "window_min": WINDOW,
        "release_id": release,
        "m": len(allp),
        "edges": len(edges),
        "stated_pairs": len(stated),
        "stated_among_edges": sum((p.upstream, p.downstream) in stated for p in edges),
        "stated_among_tested": sum((p.upstream, p.downstream) in stated for p in allp),
        "auc_stated_all_years": auc_of_stated(allp, stated),
    }
    recent = tested(datetime(2024, 1, 1, tzinfo=UTC), END)
    recent_p = {(p.upstream, p.downstream): p.p_value for p in recent}
    both = [e for e in edges if (e.upstream, e.downstream) in recent_p]
    result["validation_2024_2026"] = {
        "m": len(recent),
        "auc_stated": auc_of_stated(recent, stated),
        "edges_testable_in_2024_2026": len(both),
        "edges_also_p_below_005": sum(recent_p[(e.upstream, e.downstream)] < 0.05 for e in both),
    }
    per_year: dict[str, dict[str, int]] = {}
    for year in range(2018, 2026):
        p = tested(datetime(year, 1, 1, tzinfo=UTC), datetime(year + 1, 1, 1, tzinfo=UTC))
        rej = benjamini_hochberg([x.p_value for x in p]) if p else []
        per_year[str(year)] = {"m": len(p), "edges": sum(rej)}
    result["per_year"] = per_year
    weeks = weeks_between(START, END)
    starts = starts_by_service(events, minutes(START), weeks)
    result["calibration"] = calibration(
        starts, upstream, downstream, busy, minutes(START), weeks, WINDOW, seed=20261203
    )
    q_order = sorted(range(len(allp)), key=lambda i: allp[i].p_value)
    m = len(allp)
    q = [0.0] * m
    running = 1.0
    for rank in range(m - 1, -1, -1):  # BH adjusted p-values
        i = q_order[rank]
        running = min(running, allp[i].p_value * m / (rank + 1))
        q[i] = running
    top = sorted(
        (
            {
                "upstream": p.upstream,
                "downstream": p.downstream,
                "n_u": p.n_u,
                "n_d": p.n_d,
                "hits": p.hits,
                "p_null": p.p_null,
                "p_value": p.p_value,
                "q_value": q[i],
                "lift": p.lift,
                "stated": (p.upstream, p.downstream) in stated,
            }
            for i, p in enumerate(allp)
            if rejected[i]
        ),
        key=lambda e: float(str(e["q_value"])),
    )
    result["top_edges"] = top[:60]
    with (
        psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as connection,
        connection.cursor() as cur,
    ):
        cur.executemany(
            "insert into dependency_edge (upstream_slug, downstream_slug, window_min,"
            " method_version, release_id, scope, period, n_u, n_d, n_hits, p_null, p_value,"
            " q_value, stated_support) values (%s, %s, %s, %s, %s, 'all', '', %s, %s, %s, %s,"
            " %s, %s, %s) on conflict do nothing",
            [
                (
                    e["upstream"],
                    e["downstream"],
                    WINDOW,
                    METHOD,
                    release,
                    e["n_u"],
                    e["n_d"],
                    e["hits"],
                    e["p_null"],
                    e["p_value"],
                    e["q_value"],
                    int(bool(e["stated"])),
                )
                for e in top
            ],
        )
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "top_edges"}, indent=2))


if __name__ == "__main__":
    main()
