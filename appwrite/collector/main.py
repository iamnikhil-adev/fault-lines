"""Hourly status-page collector for an Appwrite Cloud Function (free plan: interval >= 60 minutes).

A port of worker/src/collect.ts: per host one conditional `history.json?page=1`, a fingerprint per
listed incident, a detail fetch only for new or changed ones, an open-incident set per host, and a
circuit breaker. Standard library only. At most 5 requests a second in total and 1 a second per
host. State lives in the `host_state` table (private); what the site reads is one public row of
the `site` table; each run also appends a `heartbeat` row.

Deployed by appwrite/package.py (which also bundles services.json). Tested in
tests/test_appwrite_collector.py through the pure functions below, with a fake fetch.
"""

import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import neon  # noqa: E402  optional Neon writer, dormant unless NEON_COLLECTOR_URL is set

UA = "FaultLinesResearch/0.1 (+https://github.com/iamnikhil-adev/fault-lines)"
DB = "ops"
WORKERS = 5  # one host per worker: at most 5 requests a second in total
HOST_PAUSE = 1.0  # seconds between two requests to the same host
DETAIL_BUDGET = 1200  # detail fetches per run; the rest wait for the next hour
RUN_SECONDS = 480  # stop starting new hosts after this; the function timeout is 600
BREAKER_FAILURES = 3
BREAKER_SECONDS = 2 * 3600
SITE_JSON_LIMIT = 45_000  # a row may hold 65,535 bytes in all
CODE = re.compile(r"^[A-Za-z0-9]+$")
SEVERITY = {"critical": 0, "major": 1, "minor": 2, "none": 3}

Fetch = Callable[[str, dict[str, str]], tuple[int, str | None, str]]  # status, etag, body


def fingerprint(entry: dict[str, Any]) -> str:
    text = f"{entry.get('impact')}|{entry.get('timestamp')}|{entry.get('message')}"
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def list_incidents(body: str) -> list[dict[str, Any]]:
    """Incidents on the first history page, newest month first, without scheduled maintenance."""
    months = json.loads(body).get("months")
    if not isinstance(months, list):
        raise ValueError("no months in history.json")
    return [
        {**entry, "month": index}
        for index, month in enumerate(months)
        for entry in month.get("incidents") or []
        if CODE.match(str(entry.get("code"))) and entry.get("impact") != "maintenance"
    ]


def new_host() -> dict[str, Any]:
    return {"etag": None, "failures": 0, "open_until": 0.0, "seen": {}, "open": {}}


def poll_host(
    url: str,
    host: dict[str, Any],
    fetch: Fetch,
    now: float,
    take_detail: Callable[[], bool],
    pause: Callable[[], None] = lambda: None,
    emit: Callable[[dict[str, Any]], None] | None = None,
) -> str:
    """One pass over one host. Mutates `host`; returns "ok", "failed" or "skipped" (breaker open).
    `take_detail` spends the run's detail budget."""
    if now < host["open_until"]:
        return "skipped"
    headers = {"If-None-Match": host["etag"]} if host["etag"] else {}
    try:
        status, etag, body = fetch(f"{url}/history.json?page=1", headers)
        if status == 304:
            host["failures"] = 0
            return "ok"
        if status != 200:
            raise ValueError(f"HTTP {status}")
        listed = list_incidents(body)
        prints = {entry["code"]: fingerprint(entry) for entry in listed}
        first_sight = not host["seen"] and host["etag"] is None
        if first_sight:  # older months are history, supplied elsewhere; mark them seen
            for entry in listed:
                if entry["month"] > 0:
                    host["seen"][entry["code"]] = prints[entry["code"]]
        deferred = 0
        for entry in [e for e in listed if host["seen"].get(e["code"]) != prints[e["code"]]]:
            if not take_detail():
                deferred += 1
                continue
            pause()
            code, _, text = fetch(f"{url}/incidents/{entry['code']}.json", {})
            if code != 200:
                deferred += 1  # try again next run; the host answered, so it is not a failure
                continue
            detail = json.loads(text)
            if detail.get("scheduled_for") or detail.get("impact") == "maintenance":
                host["seen"][entry["code"]] = prints[entry["code"]]
                continue
            if emit:
                emit(detail)
            if detail.get("resolved_at") is None:
                host["open"][str(entry["code"])] = {
                    "title": str(detail.get("name", ""))[:160],
                    "impact": str(detail.get("impact", "none")),
                    "created_at": str(detail.get("created_at", "")),
                }
            else:
                host["open"].pop(str(entry["code"]), None)
            host["seen"][entry["code"]] = prints[entry["code"]]
        if deferred == 0:  # keep the old ETag while work is deferred, so the page is read again
            host["etag"] = etag
        host["failures"] = 0
        return "ok"
    except Exception:  # a failed host is a result, never a crash of the whole run
        host["failures"] += 1
        if host["failures"] >= BREAKER_FAILURES:
            host["open_until"] = now + BREAKER_SECONDS
            host["failures"] = 0
        return "failed"


def open_list(states: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """Every unresolved incident, worst first, newest first within a severity."""
    rows = [
        {"service": slug, "id": code, **incident}
        for slug, host in states.items()
        for code, incident in host["open"].items()
    ]
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    rows.sort(key=lambda r: SEVERITY.get(r["impact"], 3))
    return rows


def site_row(ran_at: str, ok: int, total: int, rows: list[dict[str, str]]) -> dict[str, Any]:
    """The public row. If the list would not fit in a row it keeps the worst incidents;
    open_count always holds the full number."""
    kept = rows
    while len(json.dumps(kept, separators=(",", ":"))) > SITE_JSON_LIMIT:
        kept = kept[: int(len(kept) * 0.8)]
    return {
        "ran_at": ran_at,
        "hosts_ok": ok,
        "hosts_total": total,
        "open_count": len(rows),
        "open_json": json.dumps(kept, separators=(",", ":")),
    }


class Api:
    """The few Appwrite REST calls the collector needs, with the function's own dynamic key."""

    def __init__(self, endpoint: str, project: str, key: str) -> None:
        self.base = f"{endpoint}/tablesdb/{DB}/tables"
        self.headers = {
            "Content-Type": "application/json",
            "X-Appwrite-Project": project,
            "X-Appwrite-Key": key,
        }

    def call(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            self.base + path, data=data, headers=self.headers, method=method
        )
        with urllib.request.urlopen(request, timeout=30) as reply:
            return json.loads(reply.read() or b"{}")  # type: ignore[no-any-return]

    def list_rows(self, table: str, limit: int = 500) -> list[dict[str, Any]]:
        query = urllib.parse.quote(json.dumps({"method": "limit", "values": [limit]}))
        reply = self.call("GET", f"/{table}/rows?queries[0]={query}")
        return reply.get("rows", [])  # type: ignore[no-any-return]

    def upsert_rows(self, table: str, rows: list[dict[str, Any]]) -> None:
        for start in range(0, len(rows), 50):
            self.call("PUT", f"/{table}/rows", {"rows": rows[start : start + 50]})

    def upsert_row(self, table: str, row_id: str, data: dict[str, Any]) -> None:
        self.call("PUT", f"/{table}/rows/{row_id}", {"data": data})

    def create_row(self, table: str, data: dict[str, Any]) -> None:
        self.call("POST", f"/{table}/rows", {"rowId": "unique()", "data": data})


def real_fetch(url: str, headers: dict[str, str]) -> tuple[int, str | None, str]:
    request = urllib.request.Request(url, headers={"User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return reply.status, reply.headers.get("ETag"), reply.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, None, ""


def flush_neon(
    connection: str,
    emitted: list[tuple[str, dict[str, Any]]],
    counts: dict[str, int],
    started: float,
) -> int:
    """Normalise the fetched details and write them to Neon in one transaction."""
    import normalise  # shipped beside main.py by package.py; needs pydantic (requirements.txt)

    incidents: list[dict[str, Any]] = []
    quarantine: list[dict[str, str]] = []
    for slug, detail in emitted:
        result = normalise.statuspage(slug, [detail])
        incidents += result.incidents
        quarantine += result.quarantine
    run = {
        "started_at": datetime.fromtimestamp(started, UTC).isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "hosts_ok": counts["ok"],
        "hosts_failed": counts["failed"],
        "hosts_skipped_breaker": counts["skipped"],
    }
    return neon.send(connection, neon.statements(incidents, quarantine, run))


def main(context: Any) -> Any:
    started = time.time()
    with open(os.path.join(os.path.dirname(__file__), "services.json"), encoding="utf-8") as f:
        services = json.load(f)
    api = Api(
        os.environ["APPWRITE_FUNCTION_API_ENDPOINT"],
        os.environ["APPWRITE_FUNCTION_PROJECT_ID"],
        context.req.headers.get("x-appwrite-key", ""),
    )
    stored = {row["$id"]: row for row in api.list_rows("host_state")}
    states: dict[str, dict[str, Any]] = {}
    before: dict[str, str] = {}
    for service in services:
        row = stored.get(service["slug"])
        host = json.loads(row["state"]) if row else new_host()
        host["etag"] = row.get("etag") if row else None
        states[service["slug"]] = host
        before[service["slug"]] = json.dumps(host, sort_keys=True)

    lock = threading.Lock()
    budget = {"left": DETAIL_BUDGET}
    outcome: dict[str, str] = {}
    connection = neon.configured()
    emitted: list[tuple[str, dict[str, Any]]] = []

    def take_detail() -> bool:
        with lock:
            if budget["left"] <= 0:
                return False
            budget["left"] -= 1
            return True

    def one(service: dict[str, str]) -> None:
        if time.time() - started > RUN_SECONDS:
            outcome[service["slug"]] = "late"
            return
        last = {"t": 0.0}

        def paced_fetch(url: str, headers: dict[str, str]) -> tuple[int, str | None, str]:
            wait = HOST_PAUSE - (time.time() - last["t"])
            if wait > 0:
                time.sleep(wait)
            last["t"] = time.time()
            return real_fetch(url, headers)

        slug = service["slug"]
        outcome[slug] = poll_host(
            service["url"],
            states[service["slug"]],
            paced_fetch,
            time.time(),
            take_detail,
            lambda: time.sleep(HOST_PAUSE),
            (lambda detail: emitted.append((slug, detail))) if connection else None,
        )

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, services))

    ok = sum(1 for result in outcome.values() if result == "ok")
    neon_error: Exception | None = None
    if connection:
        counts = {
            n: sum(1 for r in outcome.values() if r == n) for n in ("ok", "failed", "skipped")
        }
        try:
            flush_neon(connection, emitted, counts, started)
        except Exception as error:  # forget what was not stored so the next run fetches it again
            neon_error = error
            for slug, detail in emitted:
                states[slug]["seen"].pop(str(detail.get("id")), None)
                states[slug]["etag"] = None
    changed = [
        {
            "$id": slug,
            "etag": host["etag"],
            "state": json.dumps({k: v for k, v in host.items() if k != "etag"}),
        }
        for slug, host in states.items()
        if json.dumps(host, sort_keys=True) != before[slug]
    ]
    api.upsert_rows("host_state", changed)
    ran_at = datetime.now(UTC).isoformat()
    rows = open_list(states)
    api.upsert_row("site", "now", site_row(ran_at, ok, len(services), rows))
    total_ms = int((time.time() - started) * 1000)
    note = f"open {len(rows)}, state rows {len(changed)}, details left {budget['left']}"
    if connection:
        note += ", neon failed" if neon_error else f", neon wrote {len(emitted)} incidents"
    api.create_row(
        "heartbeat",
        {
            "ran_at": ran_at,
            "hosts_ok": ok,
            "hosts_tried": len(services),
            "total_ms": total_ms,
            "note": note,
        },
    )
    summary = {"ok": ok, "open": len(rows), "changed": len(changed), "ms": total_ms}
    context.log(json.dumps(summary))
    if neon_error:  # a failed flush fails the run, as in the Worker (never a green run)
        raise RuntimeError(f"flush to Neon failed: {str(neon_error)[:300]}")
    return context.res.json(summary)
