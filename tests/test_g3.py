from pathlib import Path

import numpy as np

from analysis.deps.events import Incident
from analysis.deps.shift_test import WEEK
from analysis.g3 import PERIOD_START, SAMPLE_FROM, WEEKS, roles_from_csv, run

SPAN = WEEKS * WEEK


def test_roles_come_from_the_final_service_list(tmp_path: Path) -> None:
    path = tmp_path / "services.csv"
    path.write_text(
        "\n".join(["slug,role", "github,upstream", "acme,downstream", "twilio,upstream"]) + "\n",
        encoding="utf-8",
    )
    assert roles_from_csv(path) == (["github", "twilio"], ["acme"])


def incidents(planted: bool) -> tuple[list[Incident], dict[str, int]]:
    rng = np.random.default_rng(7)

    def make(service: str, start: int, impact: str = "major") -> Incident:
        return Incident(service, start, start + 30, impact)

    low, high = SAMPLE_FROM, PERIOD_START + SPAN - 200
    rows = [make("up", int(t)) for t in rng.integers(low, high, 40)]
    ups = [r.start for r in rows]
    for name in ("d1", "d2", "d3"):
        rows += [make(name, int(t), "minor") for t in rng.integers(low, high, 120)]
        if planted:
            rows += [make(name, t + 10, "minor") for t in ups]
    history = {"up": low - 1000, "d1": low - 1000, "d2": low - 1000, "d3": low - 1000}
    return rows, history | {"late": low + 1}


def test_planted_dependency_passes_and_noise_does_not() -> None:
    for planted in (True, False):
        rows, history = incidents(planted)
        result = run(rows, history, ["up"], ["d1", "d2", "d3", "late"])
        assert result["downstreams"] == ["d1", "d2", "d3"]  # late history is not eligible
        assert len(result["clusters_sampled"]) == 20 and result["n"] == 60
        assert result["pass"] is planted
        assert run(rows[::-1], history, ["up"], ["d1", "d2", "d3"]) == run(
            rows, history, ["up"], ["d1", "d2", "d3"]
        )


def test_clusters_in_shock_hours_are_excluded() -> None:
    rows, history = incidents(True)
    others = [f"o{i}" for i in range(5)]
    start = next(r.start for r in rows if r.service == "up")
    every = [r.start for r in rows if r.service == "up"]
    rows += [Incident(o, t, t + 1, "minor") for o in others for t in every]
    result = run(rows, history, ["up", *others], ["d1"])
    assert start and result["pass"] is False and result["reason"] == "no testable trials"
    assert len(result["shock_excluded"]) == 20
