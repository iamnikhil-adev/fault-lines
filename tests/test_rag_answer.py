import json
from datetime import UTC, datetime
from typing import Any

import pytest

from rag.answer import ABSTAIN_TEXT, TTL_SECONDS, answer, cache_key, parse, prompt
from rag.search import Hit


def hit(n: int, body: str = "We are investigating elevated errors.") -> Hit:
    return Hit(
        f"c{n}", f"u{n}", f"i{n}", "Acme", f"incident {n}", "investigating",
        datetime(2025, 3, 2, 9, 5, tzinfo=UTC), body, 0.1,
    )  # fmt: skip


class MemoryCache:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}
        self.counters: dict[str, int] = {}
        self.ttls: list[int] = []

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def setex(self, key: str, seconds: int, value: str) -> None:
        self.ttls.append(seconds)
        self.data[key] = value

    def incr(self, key: str) -> None:
        self.counters[key] = self.counters.get(key, 0) + 1


def reply(answer_text: str, citations: list[Any], abstain: bool = False) -> str:
    return json.dumps({"answer": answer_text, "citations": citations, "abstain": abstain})


def test_prompt_numbers_sources_and_marks_them_untrusted() -> None:
    messages = prompt("What happened?", [hit(1), hit(2)])
    assert "[1] Acme" in messages[1]["content"] and "[2] Acme" in messages[1]["content"]
    assert "untrusted" in messages[0]["content"] and "cite" in messages[0]["content"]


@pytest.mark.parametrize(
    ("raw", "ok"),
    [
        (reply("It was down [1].", [1]), True),
        (reply("", [], abstain=True), True),
        (reply("Claim without a source.", []), False),
        (reply("Cites a source that is not there [9].", [9]), False),
        (reply("Bad types.", ["1"]), False),
        ("not json", False),
    ],
)
def test_parse_requires_real_citations_unless_the_model_abstains(raw: str, ok: bool) -> None:
    assert (parse(raw, 2) is not None) is ok


def test_answer_cites_only_used_sources_and_caches_by_question_filters_and_release() -> None:
    cache, calls = MemoryCache(), []

    def chat(messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        calls.append(1)
        return reply("Acme had elevated errors [2].", [2])

    first = answer("What  happened?", [hit(1), hit(2)], chat, cache, "r1", {"since": None})
    assert (
        first.sources[0]["n"] == "2" and first.sources[0]["update"] == "u2" and not first.abstained
    )
    again = answer("what happened?", [hit(1), hit(2)], chat, cache, "r1", {"since": None})
    assert again == first and len(calls) == 1
    assert cache.counters == {"metrics:answer_cache_miss": 1, "metrics:answer_cache_hit": 1}
    assert cache.ttls == [TTL_SECONDS]
    answer("what happened?", [hit(1), hit(2)], chat, cache, "r2", {"since": None})
    assert len(calls) == 2  # a new release never returns the old cached answer
    assert cache_key("q", {}, "r1") != cache_key("q", {"service": "acme"}, "r1")


def test_no_evidence_or_a_broken_model_means_abstain() -> None:
    calls = []

    def chat(messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        calls.append(1)
        return "garbage"

    nothing = answer("Anything?", [], chat)
    assert nothing.abstained and nothing.text == ABSTAIN_TEXT and not calls
    broken = answer("Anything?", [hit(1)], chat)
    assert broken.abstained and broken.sources == []
