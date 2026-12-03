import random

import pytest

torch = pytest.importorskip("torch")  # the `ml` group; CI does not install it

from analysis import classifier as c  # noqa: E402

PROVIDERS = ["amazon-web-services", "cloudflare", "github"]
CLASSES = c.classes(PROVIDERS)
NAMES = {
    "amazon-web-services": ["AWS S3", "us-east-1"],
    "cloudflare": ["Cloudflare", "Cloudflare DNS"],
    "github": ["GitHub Actions", "GitHub"],
}
FILLER = [
    "we",
    "are",
    "investigating",
    "elevated",
    "errors",
    "for",
    "some",
    "customers",
    "and",
    "will",
    "post",
    "another",
    "update",
    "soon",
]


def synthetic(n: int, seed: int) -> tuple[list[str], list[int]]:
    """Updates naming a provider as the cause, an unnamed outside party, or neither."""
    rng = random.Random(seed)
    texts, labels = [], []
    for _ in range(n):
        label = rng.randrange(len(CLASSES))
        words = rng.sample(FILLER, 8)
        if label < len(PROVIDERS):
            words.insert(
                rng.randrange(8), f"caused by an issue at {rng.choice(NAMES[CLASSES[label]])}"
            )
        elif CLASSES[label] == "unknown":
            words.insert(rng.randrange(8), "caused by an issue at our upstream vendor")
        texts.append(" ".join(words))
        labels.append(label)
    return texts, labels


def test_tokenizer_is_deterministic_and_pads_with_zero() -> None:
    ids, mask = c.hash_tokenize(["Cloudflare DNS down", "ok"])
    ids2, _ = c.hash_tokenize(["Cloudflare DNS down", "ok"])
    assert torch.equal(ids, ids2)
    assert mask[0].sum() == 3 and mask[1].sum() == 1 and ids[1, 1] == 0


def test_classifier_learns_the_synthetic_task() -> None:
    torch.manual_seed(0)
    x, y = synthetic(300, seed=1)
    model = c.Classifier(c.TinyEncoder(dim=32, layers=1), len(CLASSES))
    losses = c.fit(model, c.hash_tokenize, x, y, epochs=10)
    assert losses[-1] < losses[0] / 2
    tx, ty = synthetic(200, seed=2)  # a different draw, never trained on
    scores = c.score(ty, c.predict(model, c.hash_tokenize, tx), len(PROVIDERS))
    assert scores.accuracy > 0.9
    assert scores.named_recall > 0.9 and scores.named_precision > 0.9
    assert scores.flagged_recall > 0.9


def test_score_counts_by_hand() -> None:
    # classes: 0 aws, 1 cloudflare, 2 unknown, 3 none
    true = [0, 0, 1, 2, 3, 3]
    pred = [0, 3, 1, 2, 0, 3]
    s = c.score(true, pred, 2)
    assert s.accuracy == pytest.approx(4 / 6)
    assert s.named_recall == pytest.approx(2 / 3)  # aws hit, aws missed, cloudflare hit
    assert s.named_precision == pytest.approx(2 / 3)  # three said a provider, one was "none"
    assert s.flagged_recall == pytest.approx(3 / 4)  # the missed aws one fell to "none"
