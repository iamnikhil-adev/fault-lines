"""Adapter and golden-file tests. Regenerate goldens with: UPDATE_GOLDEN=1 pytest -q"""

import json
import os
from pathlib import Path

import pytest

from collector.normalise import ADAPTERS, Result, canonical_json

FIXTURES = Path(__file__).parents[1] / "collector" / "fixtures"
CASES = sorted(FIXTURES.glob("*.json"))


def run(path: Path) -> Result:
    case = json.loads(path.read_text(encoding="utf-8"))
    return ADAPTERS[case["adapter"]](case["service"], case["payloads"])


def test_every_adapter_has_a_fixture() -> None:
    assert {json.loads(p.read_text(encoding="utf-8"))["adapter"] for p in CASES} == set(ADAPTERS)


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_golden_output(path: Path) -> None:
    result = run(path)
    # quarantine reasons differ between pydantic and zod, so only the count is shared
    output = {"incidents": result.incidents, "quarantined": len(result.quarantine)}
    actual = (canonical_json(output) + "\n").encode()
    golden = FIXTURES / "golden" / path.name
    if os.environ.get("UPDATE_GOLDEN"):
        golden.parent.mkdir(exist_ok=True)
        golden.write_bytes(actual)
    assert golden.read_bytes() == actual


def test_statuspage_rules() -> None:
    result = run(FIXTURES / "statuspage_basic.json")
    first, late, open_, old = result.incidents  # maintenance is dropped, not quarantined
    assert old["components"] == ["Analytics", "Management Services"]  # map form, sorted
    assert result.quarantine == []
    assert first["created_at"] == "2025-03-04T04:45:00.123Z"
    assert [u["external_id"] for u in first["updates"]] == ["u1", "u2"]
    assert first["components"] == ["API", "Web", "Ａ fullwidth", "\U0001d538 astral"]
    assert first["backfilled"] is False and late["backfilled"] is True
    assert "\x00" not in first["updates"][1]["body"] and "\r" not in first["updates"][1]["body"]
    assert "�" in first["updates"][0]["body"]
    assert open_["resolved_at"] is None and open_["updates"] == []
    assert open_["created_at"] == "2026-11-30T23:59:59.999Z"


def test_malformed_rows_are_quarantined_and_good_rows_survive() -> None:
    result = run(FIXTURES / "statuspage_malformed.json")
    assert [i["external_id"] for i in result.incidents] == ["sub-millisecond", "good"]
    fine = result.incidents[0]
    assert [u["external_id"] for u in fine["updates"]] == ["a", "b"] and fine["backfilled"]
    assert len(result.quarantine) == 6


def test_cloud_rules() -> None:
    gcp = run(FIXTURES / "gcp_basic.json")
    assert [(i["impact"], i["components"]) for i in gcp.incidents] == [("major", [])]
    assert gcp.incidents[0]["updates"][0]["body"] == "We are investigating."
    assert len(gcp.quarantine) == 2
    aws = run(FIXTURES / "aws_basic.json")
    resolved, ongoing = aws.incidents
    assert (resolved["impact"], resolved["title"]) == ("major", "Increased API error rates")
    assert resolved["resolved_at"] is not None and ongoing["resolved_at"] is None
    assert len(aws.quarantine) == 3


def test_content_hash_changes_only_with_content() -> None:
    case = json.loads((FIXTURES / "statuspage_basic.json").read_text(encoding="utf-8"))
    before = ADAPTERS["statuspage"]("example-host", case["payloads"]).incidents[0]
    case["payloads"][0]["shortlink"] = "https://changed.test"
    same = ADAPTERS["statuspage"]("example-host", case["payloads"]).incidents[0]
    case["payloads"][0]["incident_updates"][0]["body"] = "edited"
    edited = ADAPTERS["statuspage"]("example-host", case["payloads"]).incidents[0]
    assert same == before
    assert edited["uid"] == before["uid"]
    assert edited["updates"][1]["content_hash"] != before["updates"][1]["content_hash"]
