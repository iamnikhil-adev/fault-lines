import hashlib

import pytest

from analysis.samples import draw, hashes


def frame(n_hits: int = 400, n_others: int = 2000) -> list[tuple[str, bool]]:
    return [(f"h{i:04d}", True) for i in range(n_hits)] + [
        (f"o{i:04d}", False) for i in range(n_others)
    ]


def test_sets_have_the_planned_sizes_and_never_overlap() -> None:
    sets = draw(frame())
    assert {k: len(v) for k, v in sets.items()} == {"test": 200, "dev": 100, "stratum": 100}
    everything = [uid for uids in sets.values() for uid in uids]
    assert len(everything) == len(set(everything))
    hit_share = {k: sum(u.startswith("h") for u in v) for k, v in sets.items()}
    assert hit_share == {"test": 100, "dev": 60, "stratum": 0}


def test_the_draw_is_seeded_and_independent_of_input_order() -> None:
    rows = frame()
    assert draw(rows) == draw(list(reversed(rows)))
    assert draw(rows, seed=1) != draw(rows, seed=2)


def test_excluded_updates_are_never_drawn() -> None:
    skip = [f"h{i:04d}" for i in range(0, 400, 2)]
    sets = draw(frame(), exclude=skip)
    assert not set(skip) & {u for v in sets.values() for u in v}


def test_too_small_a_frame_fails_loudly() -> None:
    with pytest.raises(ValueError):
        draw(frame(n_hits=50))


def test_test_ids_are_stored_only_as_sorted_hashes() -> None:
    out = hashes(["update-b", "update-a"])
    assert out == sorted(hashlib.sha256(x.encode()).hexdigest() for x in ("update-a", "update-b"))
    assert "update" not in "".join(out)


def test_tune_draw_takes_only_unqueued_hits_and_is_seeded() -> None:
    from analysis.tune_queue import SIZE, draw_tune

    rows = frame()
    skip = [f"h{i:04d}" for i in range(0, 400, 2)]
    a = draw_tune(rows, skip)
    assert len(a) == len(set(a)) == SIZE and not set(a) & set(skip)
    assert all(u.startswith("h") for u in a) and a == draw_tune(rows, skip)
    with pytest.raises(ValueError):
        draw_tune(rows, [f"h{i:04d}" for i in range(400)])
