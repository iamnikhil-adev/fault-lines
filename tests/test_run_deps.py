from analysis.run_deps import stated_pairs


def test_stated_pairs_keep_only_tested_directions_and_drop_self_pairs() -> None:
    rows = [
        ("aws", "slack"),
        ("aws", "aws"),
        ("slack", "aws"),
        ("aws", "unlisted"),
        ("aws", "slack"),
    ]
    assert stated_pairs(rows, {"aws"}, {"slack"}) == {("aws", "slack")}
