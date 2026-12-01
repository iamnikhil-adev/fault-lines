"""Duration-model metrics and splits (PLAN 8.3). Pure numpy; no model code here.

Called by the step 4.5 model runners and tests/test_metrics.py. Rows are `analysis.dataset.Row`.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from statistics import median

import numpy as np
from numpy.typing import NDArray

from analysis.dataset import Row

TRAIN_END = datetime(2024, 1, 1, tzinfo=UTC)
VALID_END = datetime(2025, 1, 1, tzinfo=UTC)


def split(rows: Sequence[Row]) -> tuple[list[Row], list[Row], list[Row]]:
    """Train <= 2023, validate 2024, test 2025 onward, by the first update's post time."""
    train = [r for r in rows if r.posted_at < TRAIN_END]
    valid = [r for r in rows if TRAIN_END <= r.posted_at < VALID_END]
    test = [r for r in rows if r.posted_at >= VALID_END]
    return train, valid, test


def provider_median(train: Sequence[Row]) -> dict[str, float]:
    """Per-service median of observed minutes (model 1); key "" is the global median."""
    seen = [r for r in train if r.event]
    out = {s: median(r.minutes for r in seen if r.service == s) for s in {r.service for r in seen}}
    out[""] = median(r.minutes for r in seen)
    return out


def predict_median(model: dict[str, float], rows: Sequence[Row]) -> NDArray[np.float64]:
    return np.array([model.get(r.service, model[""]) for r in rows])


def concordance(
    minutes: NDArray[np.float64], event: NDArray[np.bool_], predicted: NDArray[np.float64]
) -> float:
    """Harrell's C: among comparable pairs (the shorter one is an observed event), the share where
    the longer predicted duration belongs to the longer actual one. Ties in prediction count 1/2."""
    good = total = 0.0
    for i in np.flatnonzero(event):
        later = minutes > minutes[i]
        total += later.sum()
        good += (predicted[later] > predicted[i]).sum()
        good += 0.5 * (predicted[later] == predicted[i]).sum()
    return float(good / total) if total else float("nan")


def median_abs_log_error(
    minutes: NDArray[np.float64], event: NDArray[np.bool_], predicted: NDArray[np.float64]
) -> float:
    """Median |log(actual) - log(predicted)| on uncensored rows only."""
    return float(np.median(np.abs(np.log(minutes[event] + 1) - np.log(predicted[event] + 1))))


def kaplan_meier_at(minutes: NDArray[np.float64], event: NDArray[np.bool_], t: float) -> float:
    """Share of the group with duration <= t, from the Kaplan-Meier survival estimate."""
    survival = 1.0
    for time in np.unique(minutes[event & (minutes <= t)]):
        at_risk = (minutes >= time).sum()
        survival *= 1 - ((minutes == time) & event).sum() / at_risk
    return 1 - survival


def coverage_80(
    minutes: NDArray[np.float64],
    event: NDArray[np.bool_],
    lo: NDArray[np.float64],
    hi: NDArray[np.float64],
    bins: int = 5,
) -> list[dict[str, float]]:
    """Per predicted-median bin: Kaplan-Meier share of actual durations inside [lo, hi].
    A calibrated 80% interval gives 0.8 in every bin."""
    order = np.argsort(np.sqrt(lo * hi))
    out = []
    for group in np.array_split(order, bins):
        if len(group) == 0:
            continue
        m, e = minutes[group], event[group]
        inside = kaplan_meier_at(m, e, float(hi[group].mean())) - kaplan_meier_at(
            m, e, float(lo[group].mean())
        )
        out.append({"n": float(len(group)), "coverage": inside})
    return out


def censoring_rate(rows: Sequence[Row]) -> float:
    return sum(not r.event for r in rows) / max(len(rows), 1)
