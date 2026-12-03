"""The learning loop's decision rules, kept pure so tests can pin the thresholds.

Thresholds (docs/decisions.md, 2026-12-03):
  WEEKLY_ERROR_MAX  the weekly human check halts Gemini labelling when more than 30% of the 20
                    checked labels disagree with the human (6 of 20; with 20 items the noise is
                    about +-10 points, so a lower bar would halt on luck);
  MIN_NEW_LABELS    retrain only after 100 new human-checked labels (five weekly reviews);
  RECALL_FLOOR      a new model is promoted only at 80% gate recall or better, and no worse than
                    the current model. The gate is the dev set (never trained on).
"""

from collections.abc import Sequence

WEEKLY_ERROR_MAX = 0.30
MIN_NEW_LABELS = 100
RECALL_FLOOR = 0.80
NOT_A_PROVIDER = ("none", "unknown", "unclear")

Pair = tuple[str, str]  # (human label, model label)


def error_rate(pairs: Sequence[Pair]) -> float | None:
    """Share of judged items (human label not `unclear`) where the model disagrees."""
    judged = [p for p in pairs if p[0] != "unclear"]
    return sum(h != m for h, m in judged) / len(judged) if judged else None


def named_recall(pairs: Sequence[Pair]) -> float | None:
    """Of the items where the human named a provider, the share the model named the same one."""
    positives = [p for p in pairs if p[0] not in NOT_A_PROVIDER]
    return sum(h == m for h, m in positives) / len(positives) if positives else None


def halt_reason(error: float | None, gate_now: float | None, gate_best: float | None) -> str | None:
    if error is not None and error > WEEKLY_ERROR_MAX:
        return f"weekly error rate {error:.0%} is above {WEEKLY_ERROR_MAX:.0%}"
    if gate_now is not None and gate_now < RECALL_FLOOR:
        return f"gate recall {gate_now:.1%} is below {RECALL_FLOOR:.0%}"
    if gate_now is not None and gate_best is not None and gate_now < gate_best - 1e-9:
        return f"gate recall fell from {gate_best:.1%} to {gate_now:.1%}"
    return None


def promote(current: float, candidate: float) -> tuple[bool, str]:
    """Promote only at or above the current gate score and at or above the recall floor."""
    if candidate < RECALL_FLOOR:
        return False, f"candidate gate recall {candidate:.1%} is below {RECALL_FLOOR:.0%}"
    if candidate < current - 1e-9:
        return False, f"candidate gate recall {candidate:.1%} is below current {current:.1%}"
    return True, f"candidate gate recall {candidate:.1%} meets current {current:.1%}"
