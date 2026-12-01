"""Model 2 of PLAN 8.3: XGBoost `survival:aft` on the tabular first-update features.

Called by tests/test_models.py and the step 4.5 runner. Reads `analysis.dataset.Row` lists only.
"""

from collections.abc import Sequence
from statistics import NormalDist

import numpy as np
import xgboost as xgb
from numpy.typing import NDArray

from analysis.dataset import CAP, Row

COLUMNS = [
    "provider_median_min",
    "open_same_service",
    "hour",
    "weekday",
    "n_components",
    "body_chars",
]
SIGMA = 1.0  # AFT noise scale on log minutes; fixed so the exported trees stay the whole model
PARAMS = {
    "objective": "survival:aft",
    "eval_metric": "aft-nloglik",
    "aft_loss_distribution": "normal",
    "aft_loss_distribution_scale": SIGMA,
    "tree_method": "hist",
    "learning_rate": 0.05,
    "max_depth": 3,
    "seed": 0,
}


def matrix(rows: Sequence[Row]) -> NDArray[np.float64]:
    """Feature columns in COLUMNS order; a missing provider median stays NaN (xgboost routes it)."""
    return np.array(
        [[np.nan if r.features[c] is None else r.features[c] for c in COLUMNS] for r in rows],
        dtype=np.float64,
    )


def dmatrix(rows: Sequence[Row]) -> xgb.DMatrix:
    d = xgb.DMatrix(matrix(rows), feature_names=COLUMNS)
    minutes = np.array([max(r.minutes, 0.5) for r in rows])
    event = np.array([r.event for r in rows])
    d.set_float_info("label_lower_bound", minutes)
    d.set_float_info("label_upper_bound", np.where(event, minutes, np.inf))
    return d


def train_aft(train: Sequence[Row], valid: Sequence[Row], rounds: int = 400) -> xgb.Booster:
    """Early-stopped on the validation rows' AFT negative log-likelihood."""
    return xgb.train(
        PARAMS,
        dmatrix(train),
        rounds,
        evals=[(dmatrix(valid), "valid")],
        early_stopping_rounds=30,
        verbose_eval=False,
    )


def predict_quantiles(
    model: xgb.Booster, rows: Sequence[Row], quantiles: Sequence[float] = (0.1, 0.5, 0.9)
) -> NDArray[np.float64]:
    """Minutes at each quantile, inverting the CDF: exp(margin + sigma * z), capped at 14 days.
    Rows are (n, len(quantiles))."""
    margin = model.predict(xgb.DMatrix(matrix(rows), feature_names=COLUMNS), output_margin=True)
    z = np.array([NormalDist().inv_cdf(q) for q in quantiles])
    out = np.exp(margin[:, None] + SIGMA * z[None, :])
    return np.minimum(out, CAP.total_seconds() / 60)
