from datetime import UTC, datetime

import numpy as np

from analysis import models
from analysis.dataset import Row
from analysis.run_models import evaluate, provider_quantiles, render, tabular


def row(service: str, minutes: float, median: float | None, event: bool = True) -> Row:
    features = {c: 1 for c in models.COLUMNS} | {"provider_median_min": median}
    return Row("u", service, datetime(2025, 3, 1, tzinfo=UTC), features, minutes, event)


def test_tabular_fills_missing_medians_and_flags_them() -> None:
    fill = {c: 7.0 for c in models.COLUMNS}
    x = tabular([row("a", 5, None), row("a", 5, 30.0)], fill)
    assert x.shape == (2, len(models.COLUMNS) + 1)
    assert list(x[:, 0]) == [7.0, 30.0] and list(x[:, -1]) == [1.0, 0.0]


def test_provider_quantiles_use_own_service_then_pool() -> None:
    train = [row("a", m, 1) for m in (10, 20, 30)] + [row("b", 100, 1)]
    q = provider_quantiles(train, [row("a", 1, 1), row("new", 1, 1)])
    assert q[0, 1] == 20 and q[1, 1] == np.median([10, 20, 30, 100])


def test_render_lists_every_model_and_names_the_best() -> None:
    part = [row("a", float(m), 1) for m in range(10, 60)]
    q = np.array([[5.0, float(r.minutes), 500.0] for r in part])
    one = {"valid": evaluate(part, q), "test": evaluate(part, q)}
    text = render({"provider median": one, "XGBoost AFT": one, "hazard net": one})
    assert all(n in text for n in ("provider median", "XGBoost AFT", "hazard net", "### test"))
    assert "Every model is reported, including losses" in text
