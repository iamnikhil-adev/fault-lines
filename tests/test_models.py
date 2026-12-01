from datetime import UTC, datetime

import numpy as np

from analysis.dataset import Row
from analysis.metrics import concordance, predict_median, provider_median
from analysis.models import predict_quantiles, train_aft


def synthetic(n: int, seed: int) -> list[Row]:
    """Duration depends on body length (long text -> long incident); 25% are censored early."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        chars = int(rng.integers(20, 2000))
        true = float(np.exp(2 + 0.003 * chars + rng.normal(0, 0.3)))
        cut = true * rng.uniform(0.1, 0.9) if rng.random() < 0.25 else None
        features = {
            "provider_median_min": None if i % 7 == 0 else 60.0,
            "open_same_service": 0,
            "hour": i % 24,
            "weekday": i % 7,
            "n_components": 1,
            "body_chars": chars,
        }
        rows.append(
            Row(str(i), "s", datetime(2022, 1, 1, tzinfo=UTC), features, cut or true, cut is None)
        )
    return rows


def test_aft_learns_the_signal_and_quantiles_are_ordered() -> None:
    train, valid, test = synthetic(600, 1), synthetic(150, 2), synthetic(200, 3)
    model = train_aft(train, valid)
    q = predict_quantiles(model, test)
    assert q.shape == (200, 3) and (q[:, 0] < q[:, 1]).all() and (q[:, 1] < q[:, 2]).all()
    minutes = np.array([r.minutes for r in test])
    event = np.array([r.event for r in test])
    baseline = predict_median(provider_median(train), test)
    assert concordance(minutes, event, q[:, 1]) > 0.8 > concordance(minutes, event, baseline) + 0.2
