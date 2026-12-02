import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def load() -> ModuleType:
    path = ROOT / "appwrite/collector/main.py"
    spec = importlib.util.spec_from_file_location("appwrite_collector", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load()
URL = "https://status.example.test"


def history(*months: list[dict[str, str]]) -> str:
    return json.dumps({"months": [{"incidents": entries} for entries in months]})


def entry(code: str, message: str = "m", impact: str = "minor") -> dict[str, str]:
    return {"code": code, "name": code, "message": message, "impact": impact, "timestamp": "t"}


def detail(code: str, resolved: str | None = None, impact: str = "minor") -> str:
    return json.dumps(
        {
            "id": code,
            "name": f"incident {code}",
            "impact": impact,
            "created_at": "2026-12-02T10:00:00Z",
            "resolved_at": resolved,
        }
    )


class Fake:
    """A status page: a history body, the details by code, and a record of what was asked."""

    def __init__(self, body: str, details: dict[str, str], etag: str = '"v1"') -> None:
        self.body, self.details, self.etag = body, details, etag
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, headers: dict[str, str]) -> tuple[int, str | None, str]:
        self.calls.append((url, dict(headers)))
        if url.endswith("history.json?page=1"):
            if headers.get("If-None-Match") == self.etag:
                return 304, None, ""
            return 200, self.etag, self.body
        code = url.rsplit("/", 1)[1].removesuffix(".json")
        return (200, None, self.details[code]) if code in self.details else (404, None, "")


def run(host: dict[str, Any], page: Fake, budget: int = 100) -> str:
    left = {"n": budget}

    def take() -> bool:
        left["n"] -= 1
        return left["n"] >= 0

    return str(m.poll_host(URL, host, page, 1000.0, take))


def test_first_sight_fetches_only_the_newest_month_and_tracks_open_incidents() -> None:
    page = Fake(
        history([entry("new1"), entry("new2")], [entry("old1")]),
        {"new1": detail("new1"), "new2": detail("new2", resolved="2026-12-02T11:00:00Z")},
    )
    host = m.new_host()
    assert run(host, page) == "ok"
    asked = [url.rsplit("/", 1)[1] for url, _ in page.calls]
    assert asked == ["history.json?page=1", "new1.json", "new2.json"]  # old1 is only marked seen
    assert set(host["open"]) == {"new1"} and "old1" in host["seen"] and host["etag"] == '"v1"'


def test_a_second_pass_with_the_same_etag_costs_one_request_and_changes_nothing() -> None:
    page = Fake(history([entry("a")]), {"a": detail("a")})
    host = m.new_host()
    run(host, page)
    page.calls.clear()
    assert run(host, page) == "ok"
    assert len(page.calls) == 1 and page.calls[0][1] == {"If-None-Match": '"v1"'}


def test_a_changed_incident_is_fetched_again_and_closes_when_resolved() -> None:
    host = m.new_host()
    run(host, Fake(history([entry("a", "investigating")]), {"a": detail("a")}))
    assert "a" in host["open"]
    resolved = Fake(
        history([entry("a", "resolved")]),
        {"a": detail("a", resolved="2026-12-02T12:00:00Z")},
        '"v2"',
    )
    run(host, resolved)
    assert host["open"] == {} and host["etag"] == '"v2"'


def test_a_spent_budget_defers_work_and_keeps_the_old_etag_so_the_page_is_read_again() -> None:
    page = Fake(history([entry("a"), entry("b"), entry("c")]), {c: detail(c) for c in "abc"})
    host = m.new_host()
    run(host, page, budget=1)
    assert len(host["seen"]) == 1 and host["etag"] is None
    run(host, page, budget=10)
    assert len(host["seen"]) == 3 and host["etag"] == '"v1"'


def test_maintenance_never_counts_and_a_failing_host_trips_the_breaker() -> None:
    maintenance = Fake(history([entry("m", impact="maintenance")]), {})
    host = m.new_host()
    run(host, maintenance)
    assert host["open"] == {} and host["seen"] == {}

    broken = Fake("not json", {})
    sick = m.new_host()
    results = [run(sick, broken) for _ in range(3)]
    assert results == ["failed", "failed", "failed"] and sick["open_until"] > 1000.0
    assert run(sick, broken) == "skipped"  # the breaker is open, no request is made


def test_open_list_orders_by_severity_then_newest_and_the_site_row_stays_inside_the_cap() -> None:
    minor = {"title": "x", "impact": "minor", "created_at": "2026-12-02T09:00:00Z"}
    critical = {"title": "y", "impact": "critical", "created_at": "2026-12-01T09:00:00Z"}
    ordered = m.open_list({"a": {"open": {"1": minor}}, "b": {"open": {"2": critical}}})
    assert [r["service"] for r in ordered] == ["b", "a"]
    many = [
        {"service": "s", "id": str(i), "title": "t" * 160, "impact": "minor", "created_at": "x"}
        for i in range(400)
    ]
    row = m.site_row("2026-12-02T10:00:00+00:00", 280, 286, many)
    assert row["open_count"] == 400 and len(row["open_json"]) <= m.SITE_JSON_LIMIT
    assert 0 < len(json.loads(row["open_json"])) < 400
