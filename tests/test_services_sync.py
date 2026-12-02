import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_site_and_the_worker_track_the_same_services() -> None:
    worker = json.loads((ROOT / "worker/src/services.json").read_text(encoding="utf-8"))
    site = json.loads((ROOT / "web/app/services.json").read_text(encoding="utf-8"))
    assert worker == site, "copy worker/src/services.json to web/app/services.json"
    assert len({s["slug"] for s in worker}) == len(worker)
