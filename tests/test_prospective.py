from analysis.prospective import summarise


def test_coverage_and_error_count_each_side_of_the_interval() -> None:
    rows = [(10.0, 30.0, 60.0, 40.0), (10.0, 30.0, 60.0, 5.0), (10.0, 30.0, 60.0, 90.0)]
    rows.append((10.0, 30.0, 60.0, 30.0))
    got = summarise(rows)
    assert got["n"] == 4 and got["coverage_80"] == 0.5
    assert got["below_p10"] == 0.25 and got["above_p90"] == 0.25
    assert got["median_abs_error_p50_min"] == 17.5  # errors 10, 25, 60, 0
    assert summarise([]) == {"n": 0}
