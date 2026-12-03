"""Flag files of the learning loop (data/state, git-ignored) and the append-only log."""

import json
from datetime import UTC, datetime
from pathlib import Path

from collector.probe_candidates import ROOT

STATE = ROOT / "data" / "state"
READY = STATE / "site_ready.flag"
HALT = STATE / "loop_halt.flag"
LOG = STATE / "loop.log"


def log(event: str, **fields: object) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "event": event, **fields}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")


def halt(reason: str, path: Path = HALT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{datetime.now(UTC).isoformat(timespec='seconds')} {reason}\n")
    log("halt", reason=reason)
