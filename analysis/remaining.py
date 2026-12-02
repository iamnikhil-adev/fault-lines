"""Time still to run for an incident that has already been open for a while (PLAN step 4.6).

The hazard net gives P(duration > edge) for every bin edge from the first post. For an incident
open `elapsed` minutes the question is conditional: given it has lasted this long, how much longer
at the 10th, 50th and 90th percentile. Called by the sync scoring step and tests/test_remaining.py;
pure numpy, so it runs without torch.
"""

from collections.abc import Sequence
from math import exp, log
from statistics import NormalDist

import numpy as np
from numpy.typing import NDArray

from analysis.bins import EDGES


def remaining_quantiles(
    survival: NDArray[np.float64],
    elapsed: float,
    quantiles: Sequence[float] = (0.1, 0.5, 0.9),
) -> list[float] | None:
    """Minutes still to run at each quantile, or None when the curve says nothing useful.

    `survival[j]` is P(duration > EDGES[j + 1]); the curve is 1 before the first edge. Linear in
    log time between edges. Mass left beyond the last edge is reported as running to the 14-day
    cap. None if the incident is already past the cap or the curve gave it no chance of lasting
    this long (the model and the data disagree: say nothing).
    """
    s_edges = np.concatenate([[1.0], np.asarray(survival, dtype=np.float64)])
    log_t = np.log(EDGES)
    if elapsed >= EDGES[-1]:
        return None
    here = float(np.interp(np.log(max(elapsed, EDGES[0])), log_t, s_edges))
    if here <= 1e-9:
        return None
    out = []
    for q in quantiles:
        target = (1.0 - q) * here
        # s_edges falls with time, so reverse both arrays for np.interp (needs rising x)
        at = float(np.exp(np.interp(target, s_edges[::-1], log_t[::-1])))
        out.append(max(at - elapsed, 0.0))
    return out


def lognormal_remaining(
    margin: float,
    sigma: float,
    elapsed: float,
    quantiles: Sequence[float] = (0.1, 0.5, 0.9),
) -> list[float] | None:
    """The same question for the XGBoost AFT model, whose duration is log-normal: ln T is
    Normal(margin, sigma). Given T > elapsed, the remaining time at quantile q solves
    S(elapsed + x) = (1 - q) S(elapsed). None if the model gives no chance of lasting this long."""
    normal = NormalDist()
    here = 1.0 - normal.cdf((log(max(elapsed, 1e-9)) - margin) / sigma)
    if here <= 1e-12:
        return None
    out = []
    for q in quantiles:
        total = exp(margin + sigma * normal.inv_cdf(1.0 - (1.0 - q) * here))
        out.append(min(max(total - elapsed, 0.0), EDGES[-1] - elapsed))
    return out
