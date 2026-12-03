from pathlib import Path

import pytest

from analysis.distill import (
    MAX_TOTAL,
    MIN_STRATUM,
    MIN_TOTAL,
    gpu_hours,
    select,
    sha,
    tracked_providers,
)


def frame(n_hits: int, n_others: int) -> list[tuple[str, bool]]:
    return [(f"h{i:05d}", True) for i in range(n_hits)] + [
        (f"o{i:05d}", False) for i in range(n_others)
    ]


def test_all_hits_are_taken_and_a_stratum_tops_the_set_up_to_the_minimum() -> None:
    chosen = select(frame(3_000, 20_000), [], [])
    hits = [u for u in chosen if u.startswith("h")]
    assert len(hits) == 3_000 and len(chosen) == MIN_TOTAL


def test_many_hits_are_capped_and_the_stratum_never_drops_below_its_floor() -> None:
    chosen = select(frame(15_000, 20_000), [], [])
    others = [u for u in chosen if u.startswith("o")]
    assert len(chosen) == MAX_TOTAL and len(others) == MIN_STRATUM


def test_excluded_and_sealed_test_updates_are_never_selected() -> None:
    rows = frame(6_000, 3_000)
    exclude = [f"h{i:05d}" for i in range(0, 6_000, 2)]
    sealed = [sha(f"o{i:05d}") for i in range(0, 3_000, 2)]  # known only by hash
    chosen = set(select(rows, exclude, sealed))
    assert not chosen & set(exclude)
    assert not {u for u in chosen if sha(u) in set(sealed)}


def test_selection_is_seeded_and_independent_of_input_order() -> None:
    rows = frame(6_000, 4_000)
    assert select(rows, [], []) == select(list(reversed(rows)), [], [])
    assert select(rows, [], [], seed=1) != select(rows, [], [], seed=2)


def test_budget_formula_and_cap() -> None:
    assert gpu_hours(10_000, 145) == pytest.approx(10_000 / 145 / 60)
    with pytest.raises(ValueError):
        gpu_hours(10_000_000, 145)


def test_offered_providers_are_tracked_clouds_and_every_labellable_upstream(tmp_path: Path) -> None:
    services = tmp_path / "services.csv"
    services.write_text("slug,name\ngithub,GitHub\ncloudflare,Cloudflare\n", encoding="utf-8")
    candidates = tmp_path / "candidates.csv"
    candidates.write_text(
        "slug,name,role\nstripe,Stripe,upstream\nfastly,Fastly,service\n", encoding="utf-8"
    )
    offered = tracked_providers(str(services), candidates)
    clouds = {"amazon-web-services", "microsoft-azure", "google-cloud"}
    assert set(offered) == {"github", "cloudflare", "stripe"} | clouds and "fastly" not in offered
    with pytest.raises(SystemExit):
        tracked_providers(str(services) + ".missing", candidates)
