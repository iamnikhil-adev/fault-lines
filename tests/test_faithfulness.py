from rag.faithfulness import draw


def test_draw_takes_the_same_number_of_each_kind_and_is_seeded() -> None:
    rows: list[dict[str, object]] = [
        {"id": f"{k}{i}", "kind": k} for k in "abcd" for i in range(10)
    ]
    got = draw(rows, 5)
    assert [r["kind"] for r in got].count("c") == 5 and len(got) == 20
    assert got == draw(rows, 5)
