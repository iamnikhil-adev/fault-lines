"""Model 3 of PLAN 8.3: discrete-time hazard network over embedding + tabular features.

30 log-spaced bins from 5 minutes to 14 days. Needs torch (`uv sync --group ml`; CI skips the
tests). Called by tests/test_hazard.py and the step 4.5 runner. Reads numpy arrays only.
"""

import numpy as np
import torch
from numpy.typing import NDArray
from torch import nn

from analysis.dataset import CAP

N_BINS = 30
EDGES = np.geomspace(5.0, CAP.total_seconds() / 60, N_BINS + 1)  # N_BINS intervals
Scale = tuple[NDArray[np.float32], NDArray[np.float32]]


def bin_of(minutes: NDArray[np.float64]) -> NDArray[np.int64]:
    """Index of the interval holding each duration; under 5 minutes is bin 0, the cap the last."""
    return np.clip(np.searchsorted(EDGES, minutes, side="right") - 1, 0, N_BINS - 1)


class Hazard(nn.Module):
    def __init__(self, n_inputs: int, hidden: int = 128) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(n_inputs, hidden), nn.GELU(), nn.Dropout(0.1),
            nn.Linear(hidden, hidden), nn.GELU(), nn.Linear(hidden, N_BINS),
        )  # fmt: skip

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)  # logits of the per-bin hazard


def nll(logits: torch.Tensor, k: torch.Tensor, event: torch.Tensor) -> torch.Tensor:
    """Discrete-time likelihood. An event in bin k: survive bins before k, fail in k.
    Censored in bin k: survive the bins before k (the partly observed bin k is not counted)."""
    log_h = nn.functional.logsigmoid(logits)
    log_s = nn.functional.logsigmoid(-logits)
    before = torch.arange(N_BINS, device=k.device)[None, :] < k[:, None]
    survive = (log_s * before).sum(1)
    fail = log_h.gather(1, k[:, None])[:, 0]
    return -(survive + event * fail).mean()


def fit(
    x: NDArray[np.float32],
    minutes: NDArray[np.float64],
    event: NDArray[np.bool_],
    x_valid: NDArray[np.float32],
    minutes_valid: NDArray[np.float64],
    event_valid: NDArray[np.bool_],
    epochs: int = 200,
    seed: int = 0,
) -> tuple[Hazard, Scale]:
    """Standardises on the training rows; returns the best-validation-epoch model and the scale."""
    torch.manual_seed(seed)
    scale: Scale = (x.mean(0), x.std(0) + 1e-6)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tx, vx = (torch.tensor((a - scale[0]) / scale[1], device=device) for a in (x, x_valid))
    tk, vk = (torch.tensor(bin_of(m), device=device) for m in (minutes, minutes_valid))
    te, ve = (torch.tensor(e, dtype=torch.float32, device=device) for e in (event, event_valid))
    model = Hazard(x.shape[1]).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-2)
    best, best_state, patience = float("inf"), None, 0
    for _ in range(epochs):
        model.train()
        for idx in torch.randperm(len(tx), device=device).split(256):
            opt.zero_grad()
            nll(model(tx[idx]), tk[idx], te[idx]).backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            loss = float(nll(model(vx), vk, ve))
        if loss < best:
            best, patience = loss, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            patience += 1
            if patience >= 20:
                break
    assert best_state is not None
    model.load_state_dict(best_state)
    return model.cpu().eval(), scale


def survival(model: Hazard, scale: Scale, x: NDArray[np.float32]) -> NDArray[np.float64]:
    """P(duration > EDGES[j+1]) for each bin j, shape (n, N_BINS)."""
    with torch.no_grad():
        logits = model(torch.tensor((x - scale[0]) / scale[1]))
        log_s = torch.cumsum(nn.functional.logsigmoid(-logits), dim=1)
        return log_s.exp().numpy().astype(np.float64)


def predict_quantiles(
    s: NDArray[np.float64], quantiles: tuple[float, ...] = (0.1, 0.5, 0.9)
) -> NDArray[np.float64]:
    """Minutes at each quantile by inverting the CDF 1 - S, linear in log time within a bin.
    Mass beyond the last edge is reported at the 14-day cap."""
    cdf = np.concatenate([np.zeros((len(s), 1)), 1 - s], axis=1)  # CDF at EDGES
    log_edges = np.log(EDGES)
    out = np.empty((len(s), len(quantiles)))
    for i, row in enumerate(cdf):
        for j, q in enumerate(quantiles):
            out[i, j] = np.exp(np.interp(q, row, log_edges))
    return out
