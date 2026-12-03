"""Step 3.7, component 1: a small PyTorch classifier distilled from the LLM extraction.

It predicts `upstream_named` (a tracked provider slug, "unknown" or "none") from an update's text.
`Encoder` is any module mapping (ids, mask) to a pooled vector: `HFEncoder` fine-tunes a MiniLM-size
model for the real run (needs the `ml` group and a download); `TinyEncoder` is a from-scratch
transformer with a hashing tokenizer that trains on a CPU in seconds, used by the tests and as a
smoke run. Sealed-test, dev and stratum items must be left out of `texts` by the caller (see
`analysis.distill.excluded_ids`).
"""

import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
import torch
from numpy.typing import NDArray
from torch import nn

MAX_LEN = 128
VOCAB = 8192
MINILM = "sentence-transformers/all-MiniLM-L6-v2"


def classes(providers: Sequence[str]) -> list[str]:
    return [*providers, "unknown", "none"]


class Tokenizer(Protocol):
    def __call__(self, texts: Sequence[str]) -> tuple[torch.Tensor, torch.Tensor]: ...


def hash_tokenize(texts: Sequence[str]) -> tuple[torch.Tensor, torch.Tensor]:
    """Lower-cased words hashed into VOCAB buckets (0 is padding); deterministic across runs."""
    ids = torch.zeros(len(texts), MAX_LEN, dtype=torch.long)
    for row, text in enumerate(texts):
        words = text.lower().split()[:MAX_LEN]
        for col, word in enumerate(words):
            ids[row, col] = 1 + zlib.crc32(word.encode()) % (VOCAB - 1)
    return ids, (ids > 0).long()


class TinyEncoder(nn.Module):
    def __init__(self, dim: int = 64, layers: int = 2, heads: int = 4) -> None:
        super().__init__()
        self.dim = dim
        self.embed = nn.Embedding(VOCAB, dim, padding_idx=0)
        self.position = nn.Embedding(MAX_LEN, dim)
        block = nn.TransformerEncoderLayer(dim, heads, dim * 2, 0.0, batch_first=True)
        self.layers = nn.TransformerEncoder(block, layers, enable_nested_tensor=False)

    def forward(self, ids: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        x = self.embed(ids) + self.position(torch.arange(ids.shape[1], device=ids.device))
        x = self.layers(x, src_key_padding_mask=mask == 0)
        keep = mask.unsqueeze(-1).to(x.dtype)
        pooled: torch.Tensor = (x * keep).sum(1) / keep.sum(1).clamp(min=1)  # mean, real tokens
        return pooled


class HFEncoder(nn.Module):
    """A pretrained MiniLM-size encoder from the hub; mean-pooled."""

    def __init__(self, name: str = MINILM, revision: str | None = None) -> None:
        super().__init__()
        from transformers import AutoModel

        self.model = AutoModel.from_pretrained(name, revision=revision)
        self.dim = int(self.model.config.hidden_size)

    def forward(self, ids: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        x = self.model(input_ids=ids, attention_mask=mask).last_hidden_state
        keep = mask.unsqueeze(-1).to(x.dtype)
        pooled: torch.Tensor = (x * keep).sum(1) / keep.sum(1).clamp(min=1)
        return pooled


def hf_tokenizer(name: str = MINILM, revision: str | None = None) -> Tokenizer:
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(name, revision=revision)

    def run(texts: Sequence[str]) -> tuple[torch.Tensor, torch.Tensor]:
        out = tok(
            list(texts), truncation=True, max_length=MAX_LEN, padding=True, return_tensors="pt"
        )
        return out["input_ids"], out["attention_mask"]

    return run


class Classifier(nn.Module):
    def __init__(self, encoder: Any, n_classes: int) -> None:
        super().__init__()
        self.encoder = encoder
        self.head = nn.Linear(encoder.dim, n_classes)

    def forward(self, ids: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        logits: torch.Tensor = self.head(self.encoder(ids, mask))
        return logits


def fit(
    model: Classifier,
    tokenize: Tokenizer,
    texts: Sequence[str],
    labels: Sequence[int],
    epochs: int = 8,
    lr: float = 3e-3,
    batch: int = 32,
    seed: int = 0,
    device: str = "cpu",
) -> list[float]:
    """Cross-entropy fine-tuning; returns the mean loss of each epoch."""
    gen = torch.Generator().manual_seed(seed)
    model.to(device).train()
    optimiser = torch.optim.AdamW(model.parameters(), lr=lr)
    y = torch.tensor(list(labels))
    losses: list[float] = []
    for _ in range(epochs):
        order = torch.randperm(len(texts), generator=gen).tolist()
        total = 0.0
        for start in range(0, len(order), batch):
            pick = order[start : start + batch]
            ids, mask = tokenize([texts[i] for i in pick])
            logits = model(ids.to(device), mask.to(device))
            loss = nn.functional.cross_entropy(logits, y[pick].to(device))
            optimiser.zero_grad()
            loss.backward()  # type: ignore[no-untyped-call]
            optimiser.step()
            total += float(loss.detach()) * len(pick)
        losses.append(total / len(order))
    return losses


@torch.no_grad()
def predict(
    model: Classifier,
    tokenize: Tokenizer,
    texts: Sequence[str],
    batch: int = 128,
    device: str = "cpu",
) -> NDArray[np.int64]:
    model.to(device).eval()
    out: list[int] = []
    for start in range(0, len(texts), batch):
        ids, mask = tokenize(texts[start : start + batch])
        out += model(ids.to(device), mask.to(device)).argmax(1).tolist()
    return np.array(out, dtype=np.int64)


@dataclass(frozen=True)
class Scores:
    accuracy: float
    named_recall: float  # of items labelled with a provider, the share predicted as that provider
    named_precision: float  # of items predicted as a provider, the share that are right
    flagged_recall: (
        float  # prefilter view: labelled anything but "none", predicted anything but "none"
    )


def score(
    true: Sequence[int] | NDArray[np.int64],
    pred: Sequence[int] | NDArray[np.int64],
    n_providers: int,
) -> Scores:
    t, p = np.asarray(true), np.asarray(pred)
    none = n_providers + 1
    named = t < n_providers
    said = p < n_providers
    flagged = t != none
    return Scores(
        accuracy=float((t == p).mean()),
        named_recall=float((p[named] == t[named]).mean()) if named.any() else float("nan"),
        named_precision=float((p[said] == t[said]).mean()) if said.any() else float("nan"),
        flagged_recall=float((p[flagged] != none).mean()) if flagged.any() else float("nan"),
    )
