"""The "site is up and working" gate of the learning loop.

Passes only when (1) the Vercel site answers 200, (2) the hourly Appwrite collector wrote its public
row in the last 24 hours, and (3) the step 4.6 checks pass (saved hazard net plus its tests).
Writes data/state/site_ready.flag with the time and each result, and removes it when any check
fails; every run is logged to data/state/loop.log.
"""

import json
import subprocess
import sys
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from analysis.learning import state
from collector.probe_candidates import ROOT

SITE = "https://fault-lines-eight.vercel.app"
APPWRITE_ROW = "https://sgp.cloud.appwrite.io/v1/tablesdb/ops/tables/site/rows/now"
APPWRITE_PROJECT = "6b103397001d02998dfe"  # public identifier (web/app/live.tsx)
MAX_AGE = timedelta(hours=24)
Result = tuple[bool, str]


def get(url: str, headers: dict[str, str] | None = None) -> tuple[int, str]:
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return int(reply.status), reply.read().decode("utf-8", "replace")


def check_site(fetch: Callable[..., tuple[int, str]] = get) -> Result:
    try:
        status, _ = fetch(SITE)
    except OSError as err:
        return False, f"site: {type(err).__name__}"
    return status == 200, f"site: HTTP {status}"


def check_collector(
    fetch: Callable[..., tuple[int, str]] = get, now: datetime | None = None
) -> Result:
    try:
        _, body = fetch(APPWRITE_ROW, {"X-Appwrite-Project": APPWRITE_PROJECT})
        ran_at = datetime.fromisoformat(json.loads(body)["ran_at"].replace("Z", "+00:00"))
    except (OSError, ValueError, KeyError):
        return False, "collector: no readable heartbeat row"
    age = (now or datetime.now(UTC)) - ran_at
    return age <= MAX_AGE, f"collector: last run {age.total_seconds() / 3600:.1f} h ago"


def check_models(run: Callable[[list[str]], int] | None = None) -> Result:
    saved = ROOT / "data" / "models" / "hazard.pt"
    if not saved.exists():
        return False, "4.6: data/models/hazard.pt missing"
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "tests/test_score_open.py",
        "tests/test_remaining.py",
    ]
    code = (run or (lambda c: subprocess.run(c, cwd=ROOT, capture_output=True).returncode))(cmd)
    return code == 0, f"4.6: tests {'pass' if code == 0 else 'fail'}"


def run(checks: list[Result] | None = None) -> bool:
    results = checks or [check_site(), check_collector(), check_models()]
    ok = all(passed for passed, _ in results)
    notes = [note for _, note in results]
    if ok:
        state.STATE.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        state.READY.write_text(stamp + "\n" + "\n".join(notes) + "\n")
    else:
        state.READY.unlink(missing_ok=True)
    state.log("site_ready", ok=ok, checks=notes)
    return ok
