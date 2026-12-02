"""Per-service stats against the service's own trailing 12-month baseline (PLAN step 4.7).

Called by `analysis.daily.snapshot` and tests/test_service_stats.py. Reads incident rows as
(service, created_at, impact, backfilled); returns one small dict per service.

The current figure is the number of incidents first posted in the last 30 days. The baseline is
the same count in each of the 12 consecutive 30-day windows before that. A service is called
"unusual" only when it is clearly above its own history, so a quiet service is not flattered and
a noisy one is not blamed for being noisy.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta
from math import sqrt
from statistics import mean, stdev
from typing import Any

WINDOW = timedelta(days=30)
BASELINE_WINDOWS = 12
MIN_CURRENT = 3  # fewer incidents than this is never "unusual"
SIGMAS = 2.0


def compute(
    rows: Iterable[tuple[str, datetime, str, bool]], as_of: datetime
) -> dict[str, dict[str, Any]]:
    """Late-posted incidents (backfilled) and impact "none" are left out, as in the analysis."""
    times: dict[str, list[datetime]] = defaultdict(list)
    for service, created_at, impact, backfilled in rows:
        if not backfilled and impact != "none" and created_at <= as_of:
            times[service].append(created_at)
    out: dict[str, dict[str, Any]] = {}
    for service, posted in sorted(times.items()):
        current = sum(as_of - WINDOW < t <= as_of for t in posted)
        counts = [
            sum(as_of - WINDOW * (k + 2) < t <= as_of - WINDOW * (k + 1) for t in posted)
            for k in range(BASELINE_WINDOWS)
        ]
        # a baseline needs history that reaches into the oldest of the twelve windows
        complete = min(posted) <= as_of - WINDOW * BASELINE_WINDOWS
        entry: dict[str, Any] = {"current_30d": current, "baseline": None, "unusual": False}
        if complete:
            m, s = mean(counts), stdev(counts)
            spread = max(s, sqrt(m))  # counts are at least as noisy as Poisson
            entry["baseline"] = {
                "mean_30d": round(m, 3),
                "sd_30d": round(s, 3),
                "ratio": round(current / m, 2) if m else None,
            }
            entry["unusual"] = current >= MIN_CURRENT and current > m + SIGMAS * spread
        out[service] = entry
    return out
