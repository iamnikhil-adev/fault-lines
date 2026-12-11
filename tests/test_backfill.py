import json
from pathlib import Path

from collector.backfill import backfill_statuspage, load_saved, select_pilot
from collector.net import Fetcher, Response


class Stub(Fetcher):
    def __init__(self, pages: dict[str, bytes]) -> None:
        super().__init__("TestAgent/1")
        self.pages = pages
        self.asked: list[str] = []

    def get(self, url: str, retries: int = 2) -> Response:
        self.asked.append(url)
        body = self.pages.get(url)
        return Response(404, url) if body is None else Response(200, url, body)


def history(*incidents: dict[str, str]) -> bytes:
    return json.dumps({"months": [{"incidents": list(incidents)}]}).encode()


def test_backfill_resumes_and_refetches_only_open_incidents(tmp_path: Path) -> None:
    pages = {
        "https://s.test/history.json?page=1": history(
            {"code": "done", "impact": "minor"},
            {"code": "open", "impact": "major"},
            {"code": "plan", "impact": "maintenance"},
            {"code": "../evil", "impact": "minor"},
        ),
        "https://s.test/incidents/done.json": b'{"resolved_at": "2025-01-01T00:00:00Z"}',
        "https://s.test/incidents/open.json": b'{"resolved_at": null}',
    }
    first = backfill_statuspage(Stub(pages), "s", "https://s.test", 2, tmp_path)
    assert (first["listed"], first["saved"], first["failed"], first["bad_pages"]) == (2, 2, 0, 1)
    again = Stub(pages)
    second = backfill_statuspage(again, "s", "https://s.test", 1, tmp_path)
    assert (second["present"], second["saved"]) == (1, 1)
    assert "https://s.test/incidents/done.json" not in again.asked
    assert load_saved(tmp_path / "s" / "incidents" / "open.json.gz") == {"resolved_at": None}


def test_pilot_selection_is_seeded_and_applies_the_history_rules() -> None:
    candidates = [
        {"slug": f"d{i:02d}", "role": "downstream", "platform": "statuspage"} for i in range(80)
    ] + [{"slug": "up", "role": "upstream", "platform": "statuspage"}]
    depth = [
        {
            "slug": r["slug"],
            "result": "ok",
            "earliest_month": "2018-12" if r["slug"] < "d70" or r["slug"] == "up" else "2019-01",
            "months_history": "96",
        }
        for r in candidates
    ]
    pilot = select_pilot(candidates, depth)
    assert pilot == select_pilot(list(reversed(candidates)), depth)
    assert pilot["upstream"] == ["up"] and len(pilot["downstream"]) == 50
    assert all(slug < "d70" for slug in pilot["downstream"])


def test_a_moved_page_falls_back_to_the_v2_api(tmp_path: Path) -> None:
    body = (
        b'{"incidents": [{"id": "A1", "impact": "minor"}, {"id": "M2", "impact": "maintenance"}]}'
    )
    report = backfill_statuspage(
        Stub({"https://s.test/api/v2/incidents.json": body}), "s", "https://s.test", 2, tmp_path
    )
    assert (report["saved"], report["bad_pages"]) == (1, 2)
    assert load_saved(tmp_path / "s" / "incidents" / "A1.json.gz")["id"] == "A1"


def test_a_moved_page_with_a_web_page_for_an_api_is_a_failure(tmp_path: Path) -> None:
    stub = Stub({"https://s.test/api/v2/incidents.json": b"<html>"})
    report = backfill_statuspage(stub, "s", "https://s.test", 1, tmp_path)
    assert (report["failed"], report["saved"]) == (1, 0)
