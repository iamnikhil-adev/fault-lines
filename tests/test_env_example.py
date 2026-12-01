from pathlib import Path

PUBLIC = {"USER_AGENT", "REDIS_URL"}


def test_env_example_holds_no_credentials() -> None:
    lines = Path(__file__).parents[1].joinpath(".env.example").read_text().splitlines()
    pairs = dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))
    assert pairs.keys() >= PUBLIC
    assert {name for name, value in pairs.items() if value and name not in PUBLIC} == set()
