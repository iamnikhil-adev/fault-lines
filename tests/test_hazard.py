import numpy as np
import pytest

torch = pytest.importorskip("torch")  # the `ml` group; CI does not install it

from analysis import hazard  # noqa: E402


def test_bins_cover_five_minutes_to_fourteen_days() -> None:
    assert hazard.EDGES[0] == pytest.approx(5) and hazard.EDGES[-1] == pytest.approx(14 * 24 * 60)
    assert list(hazard.bin_of(np.array([1.0, 5.0, 1e9]))) == [0, 0, hazard.N_BINS - 1]


def test_nll_is_the_hand_computed_likelihood() -> None:
    logits = torch.zeros(1, hazard.N_BINS)  # hazard 1/2 in every bin
    k = torch.tensor([2])
    event = hazard.nll(logits, k, torch.tensor([1.0]))
    censored = hazard.nll(logits, k, torch.tensor([0.0]))
    assert float(event) == pytest.approx(3 * np.log(2))  # survive twice, fail once
    assert float(censored) == pytest.approx(2 * np.log(2))


def test_hazard_net_learns_a_duration_signal() -> None:
    rng = np.random.default_rng(0)

    def data(n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        x = rng.normal(size=(n, 8)).astype(np.float32)
        minutes = np.exp(4 + 1.2 * x[:, 0] + rng.normal(0, 0.3, n))
        return x, np.minimum(minutes, 14 * 24 * 60), np.ones(n, dtype=bool)

    (x, m, e), (xv, mv, ev), (xt, mt, _) = data(2000), data(400), data(400)
    model, scale = hazard.fit(x, m, e, xv, mv, ev, epochs=60)
    s = hazard.survival(model, scale, xt)
    assert s.shape == (400, hazard.N_BINS) and (np.diff(s, axis=1) <= 1e-9).all()
    q = hazard.predict_quantiles(s)
    assert (q[:, 0] <= q[:, 1]).all() and (q[:, 1] <= q[:, 2]).all()
    assert np.corrcoef(np.log(q[:, 1]), np.log(mt))[0, 1] > 0.7
