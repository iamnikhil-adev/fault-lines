"""Synthetic duration rows for model tests and the Worker parity fixture (no real data)."""

from datetime import UTC, datetime

import numpy as np

from analysis.dataset import Row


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
