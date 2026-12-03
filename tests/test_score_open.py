from pathlib import Path

from analysis.score_open import score


def test_a_missing_model_is_reported_not_raised(tmp_path: Path) -> None:
    assert "missing" in score(None, tmp_path / "hazard.pt")  # type: ignore[arg-type]
