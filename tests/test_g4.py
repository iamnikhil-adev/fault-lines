import pytest

from analysis.g4 import THRESHOLD, score

Item = tuple[str, str, bool]


def test_recall_counts_only_positives_and_requires_the_same_provider() -> None:
    items: list[Item] = [
        ("cloudflare", "cloudflare", True),  # recovered
        ("cloudflare", "fastly", True),  # wrong provider
        ("github", "none", True),  # missed
        ("github", "github", True),  # recovered
        ("none", "none", False),  # not a positive
        ("unknown", "unknown", False),  # not a positive
        ("unclear", "none", False),  # left out
    ]
    out = score(items)
    assert out["positives"] == 4 and out["recovered"] == 2 and out["recall"] == 0.5
    assert out["wrong_provider"] == 1 and out["missed_as"] == {"none": 1}
    assert out["unclear_left_out"] == 1 and out["pass"] is False


def test_pass_is_at_the_pre_registered_threshold() -> None:
    four_of_five: list[Item] = [("aws", "aws", True)] * 4 + [("aws", "none", True)]
    assert THRESHOLD == 0.8 and score(four_of_five)["pass"] is True
    assert score([("aws", "aws", True)] * 3 + [("aws", "none", True)] * 2)["pass"] is False


def test_precision_counts_false_alarms_on_negatives() -> None:
    items: list[Item] = [("aws", "aws", True), ("none", "aws", False), ("none", "none", False)]
    out = score(items)
    assert out["model_named"] == 2 and out["precision"] == 0.5


def test_reweighting_lets_the_rare_hits_count_as_often_as_they_do_in_the_corpus() -> None:
    # 3 hits (2 recovered) and 7 others (0 of 1 positive recovered), in a corpus that is 10% hits
    hits: list[Item] = [("aws", "aws", True), ("aws", "aws", True), ("aws", "none", True)]
    others: list[Item] = [("aws", "none", False)] + [("none", "none", False)] * 6
    out = score(hits + others, population_hit_share=0.1)
    assert out["recall"] == pytest.approx(0.5)
    # weights: each hit 0.1/3, the one positive other 0.9/7 -> (2 * 0.0333) / (3 * 0.0333 + 0.1286)
    assert out["reweighted_recall"] == pytest.approx((2 * 0.1 / 3) / (3 * 0.1 / 3 + 0.9 / 7))


def test_nothing_to_score_gives_no_rate() -> None:
    out = score([("none", "none", False)])
    assert out["recall"] is None and out["pass"] is False
