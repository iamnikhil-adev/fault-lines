"""Duration bins of the discrete-time hazard model (PLAN 8.3): 30 log-spaced bins, 5 min to 14 d.

Kept apart from analysis.hazard so code that needs only the bins does not import torch.
"""

import numpy as np
from numpy.typing import NDArray

from analysis.dataset import CAP

N_BINS = 30
EDGES = np.geomspace(5.0, CAP.total_seconds() / 60, N_BINS + 1)  # N_BINS intervals


def bin_of(minutes: NDArray[np.float64]) -> NDArray[np.int64]:
    """Index of the interval holding each duration; under 5 minutes is bin 0, the cap the last."""
    return np.clip(np.searchsorted(EDGES, minutes, side="right") - 1, 0, N_BINS - 1)
