import numpy as np

from analysis.metrics import concordance, predict_median, provider_median
from analysis.models import predict_quantiles, train_aft
from analysis.synthetic import synthetic


def test_aft_learns_the_signal_and_quantiles_are_ordered() -> None:
    train, valid, test = synthetic(600, 1), synthetic(150, 2), synthetic(200, 3)
    model = train_aft(train, valid)
    q = predict_quantiles(model, test)
    assert q.shape == (200, 3) and (q[:, 0] < q[:, 1]).all() and (q[:, 1] < q[:, 2]).all()
    minutes = np.array([r.minutes for r in test])
    event = np.array([r.event for r in test])
    baseline = predict_median(provider_median(train), test)
    assert concordance(minutes, event, q[:, 1]) > 0.8 > concordance(minutes, event, baseline) + 0.2
