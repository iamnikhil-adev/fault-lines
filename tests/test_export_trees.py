import json

import numpy as np
import xgboost as xgb

from analysis import models
from analysis.export_trees import export, margin
from analysis.synthetic import synthetic


def rows_of(matrix: np.ndarray) -> list[list[float | None]]:
    return [[None if np.isnan(v) else float(v) for v in r] for r in matrix]


def test_exported_trees_reproduce_the_booster_margin() -> None:
    train, valid, test = synthetic(600, 1), synthetic(150, 2), synthetic(200, 3)
    booster = models.train_aft(train, valid)
    model = json.loads(json.dumps(export(booster)))  # survives a JSON round trip
    x = models.matrix(test)
    assert np.isnan(x).any()  # missing provider medians are exercised
    expected = booster.predict(xgb.DMatrix(x, feature_names=models.COLUMNS), output_margin=True)
    got = np.array([margin(model, row) for row in rows_of(x)])
    # xgboost sums float32 leaves; the JSON evaluator sums float64, so the bound is 1e-4 here
    # and the Worker is held to 1e-6 against this evaluator instead.
    assert np.abs(got - expected).max() < 1e-4
    assert (
        model["columns"] == models.COLUMNS and len(model["trees"]) == booster.num_boosted_rounds()
    )
