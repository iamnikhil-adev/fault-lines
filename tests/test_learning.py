import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from analysis.learning import gates, providers, site_ready, state


def test_error_rate_and_recall_ignore_unclear_and_non_providers() -> None:
    pairs = [("github", "github"), ("none", "github"), ("unclear", "none"), ("stripe", "none")]
    assert gates.error_rate(pairs) == pytest.approx(2 / 3)
    assert gates.named_recall(pairs) == pytest.approx(1 / 2)
    assert gates.error_rate([("unclear", "none")]) is None


def test_the_loop_halts_on_a_bad_week_or_a_falling_or_low_gate_and_not_otherwise() -> None:
    assert gates.halt_reason(0.30, 0.92, 0.92) is None  # at the threshold is still fine
    assert "error rate" in (gates.halt_reason(0.35, 0.92, 0.92) or "")
    assert "fell" in (gates.halt_reason(0.10, 0.88, 0.92) or "")
    assert "below" in (gates.halt_reason(0.10, 0.75, None) or "")
    assert gates.halt_reason(None, None, None) is None


def test_promotion_needs_the_floor_and_at_least_the_current_score() -> None:
    assert gates.promote(0.923, 0.923)[0]  # equal is enough
    assert gates.promote(0.85, 0.90)[0]
    assert not gates.promote(0.923, 0.90)[0]
    assert not gates.promote(0.70, 0.79)[0]  # better than current but under the 80% floor


def test_batch_answers_are_validated_and_bad_entries_are_dropped() -> None:
    offered = ["cloudflare"]
    raw = json.dumps(
        {
            "labels": [
                {"id": 1, "upstream_named": "cloudflare", "stated_start_at": None},
                {"id": 2, "upstream_named": "not-offered", "stated_start_at": None},
                {"id": 3, "upstream_named": "none", "stated_start_at": "2026-12-01 10:00"},
                {"id": 9, "upstream_named": "none", "stated_start_at": None},  # beyond the batch
                {"id": 1, "upstream_named": "none", "stated_start_at": None},  # duplicate id
                "garbage",
            ]
        }
    )
    got = providers.parse_batch(raw, 3, offered)
    assert sorted(got) == [1, 3] and got[1]["upstream_named"] == "cloudflare"
    assert providers.parse_batch("not json", 3, offered) == {}


def test_a_missing_key_is_named_and_a_present_key_never_appears_in_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(providers.GEMINI_KEY, raising=False)
    with pytest.raises(providers.Unavailable, match=providers.GEMINI_KEY):
        providers.gemini("m")("system", "user")
    monkeypatch.setenv(providers.GROQ_KEY, "sk-secret-value")

    def down(*_a: Any, **_k: Any) -> Any:
        raise providers.Unavailable("HTTP 503")

    monkeypatch.setattr(providers, "send", down)
    with pytest.raises(providers.Unavailable) as why:
        providers.chat(providers.GROQ_URL, providers.GROQ_KEY, "g")("system", "user")
    assert "sk-secret-value" not in str(why.value)


def test_a_key_falls_back_to_the_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_text("OTHER=x\nGROQ_API_KEY='gsk_file'\n", encoding="utf-8")
    monkeypatch.setattr(providers, "ENV_FILE", env)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert providers.secret("GROQ_API_KEY") == "gsk_file", "read the wrong file"
    monkeypatch.setenv("GROQ_API_KEY", "gsk_env")
    assert providers.secret("GROQ_API_KEY") == "gsk_env"  # the environment wins
    assert providers.dotenv_value("MISSING", env) is None


def test_a_busy_server_is_retried_and_then_given_up_on(monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import urllib.error
    import urllib.request

    calls = []

    def opener(replies: list[int]) -> Any:
        def urlopen(request: Any, timeout: float) -> Any:
            calls.append(1)
            code = replies.pop(0)
            if code != 200:
                raise urllib.error.HTTPError("u", code, "busy", {}, None)  # type: ignore[arg-type]
            return io.BytesIO(b'{"ok": true}')

        return urlopen

    monkeypatch.setattr(providers, "RETRY_WAIT", 0)
    monkeypatch.setattr(urllib.request, "urlopen", opener([503, 503, 200]))
    assert providers.send("https://x.test", {}) == {"ok": True} and len(calls) == 3
    monkeypatch.setattr(urllib.request, "urlopen", opener([503, 503, 503]))
    with pytest.raises(providers.Unavailable, match="503"):
        providers.send("https://x.test", {})
    monkeypatch.setattr(urllib.request, "urlopen", opener([401]))
    with pytest.raises(providers.Unavailable, match="401"):  # a rejected key is not retried
        providers.send("https://x.test", {})


def test_site_ready_writes_the_flag_only_when_every_check_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(state, "STATE", tmp_path)
    monkeypatch.setattr(state, "READY", tmp_path / "site_ready.flag")
    monkeypatch.setattr(state, "LOG", tmp_path / "loop.log")
    assert site_ready.run([(True, "site: HTTP 200"), (True, "collector: 1 h"), (True, "4.6: ok")])
    assert state.READY.exists() and "site: HTTP 200" in state.READY.read_text()
    assert not site_ready.run([(True, "a"), (False, "collector: stale")])
    assert not state.READY.exists()  # a failing check takes the flag away
    assert len(state.LOG.read_text().splitlines()) == 2


def test_collector_check_uses_the_24_hour_window() -> None:
    now = datetime(2026, 12, 3, 12, tzinfo=UTC)

    def fetch(ran_at: str) -> Any:
        return lambda *_a, **_k: (200, json.dumps({"ran_at": ran_at}))

    assert site_ready.check_collector(fetch("2026-12-03T00:00:00Z"), now)[0]
    assert not site_ready.check_collector(fetch("2026-12-01T00:00:00Z"), now)[0]


def test_halt_writes_the_flag_and_the_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(state, "STATE", tmp_path)
    monkeypatch.setattr(state, "LOG", tmp_path / "loop.log")
    state.halt("weekly error rate 40% is above 30%", tmp_path / "halt.flag")
    assert "40%" in (tmp_path / "halt.flag").read_text()
    assert json.loads((tmp_path / "loop.log").read_text())["event"] == "halt"
