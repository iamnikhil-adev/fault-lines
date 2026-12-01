"""Step 1.1: probe each candidate's platform and robots.txt verdict.

Usage: python -m collector.probe_candidates
Writes data/services.candidates.csv (disallowed and duplicate hosts dropped) and
data/dropped.candidates.csv (git-ignored, with reasons).
"""

import csv
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from collector.net import Fetcher, Response

ROOT = Path(__file__).parents[1]
SEED = ROOT / "collector" / "candidates_seed.txt"
OUT = ROOT / "data" / "services.candidates.csv"
DROPPED = ROOT / "data" / "dropped.candidates.csv"
# Big clouds use their own feeds (steps 1.2 and 1.3): (platform, path the collector will read).
CLOUDS = {
    "status.cloud.google.com": ("gcp", "/incidents.json"),
    "health.aws.amazon.com": ("aws", "/health/status"),
    "azure.status.microsoft": ("azure", "/en-us/status"),
}
# Atlassian Statuspage robots.txt disallows /api/, so it is detected from history.json.
HISTORY = "/history.json?page=1"
HISTORY_PATHS = (HISTORY, "/incidents/x.json")
API_PATHS = ("/api/v2/status.json", "/api/v2/incidents.json")
MARKERS = (
    ("incident.io", "incident.io"),
    ("instatus", "instatus"),
    ("status.io", "status.io"),
    ("betterstack", "betterstack"),
)
FIELDS = [
    "slug",
    "name",
    "role",
    "category",
    "status_url",
    "platform",
    "page_id",
    "robots_verdict",
    "api_robots",
    "terms_note",
]
TERMS_NOTE = "not individually reviewed"


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def read_seed(path: Path = SEED) -> list[dict[str, str]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        name, url, role, category = line.split("|")
        rows.append(
            {
                "slug": slugify(name),
                "name": name,
                "status_url": url,
                "role": role,
                "category": category,
            }
        )
    return rows


def as_json(reply: Response) -> Any:
    if not reply.ok:
        return None
    try:
        return json.loads(reply.body)
    except ValueError:
        return None


def probe(fetcher: Fetcher, row: dict[str, str]) -> dict[str, str]:
    out = row | {"platform": "", "page_id": "", "api_robots": "", "terms_note": TERMS_NOTE}
    url = row["status_url"].rstrip("/")
    parts = urlsplit(url)
    if parts.netloc in CLOUDS:
        platform, path = CLOUDS[parts.netloc]
        origin = f"https://{parts.netloc}"
        return out | {"platform": platform, "robots_verdict": verdict(fetcher, origin, (path,))}
    reply = fetcher.get(url + HISTORY, retries=1)
    if reply.url.endswith(HISTORY):  # follow a move to another host
        url = reply.url.removesuffix(HISTORY)
        out["status_url"] = url
    history = as_json(reply)
    if isinstance(history, dict) and isinstance(history.get("months"), list):
        page = (history.get("page_status") or {}).get("page") or {}
        return out | {
            "platform": "statuspage",
            "page_id": str(page.get("subdomain") or ""),
            "robots_verdict": verdict(fetcher, url, HISTORY_PATHS),
            "api_robots": verdict(fetcher, url, API_PATHS),
        }
    data = as_json(fetcher.get(url + API_PATHS[0], retries=1))
    page = data.get("page") if isinstance(data, dict) else None
    if isinstance(page, dict) and page.get("id"):
        allowed = verdict(fetcher, url, API_PATHS)
        return out | {
            "platform": "statuspage-compatible",
            "page_id": str(page["id"]),
            "robots_verdict": allowed,
            "api_robots": allowed,
        }
    home = fetcher.get(url, retries=1)
    out["robots_verdict"] = verdict(fetcher, url, ("/",))
    if home.ok:
        html = home.body.decode("utf-8", "replace").lower()
        out["platform"] = next((p for marker, p in MARKERS if marker in html), "other")
    else:
        out["platform"] = "unreachable"
    return out


def verdict(fetcher: Fetcher, base: str, paths: tuple[str, ...]) -> str:
    if fetcher.robots(base)[1] is None:
        return "unreachable"
    return "allowed" if all(fetcher.allowed(base + path) for path in paths) else "disallowed"


def split_dropped(
    rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    kept: list[dict[str, str]] = []
    dropped: list[dict[str, str]] = []
    seen: dict[str, str] = {}
    for row in rows:
        key = row["page_id"] or row["status_url"]
        if row["robots_verdict"] == "disallowed":
            dropped.append(row | {"reason": "robots.txt disallows"})
        elif row["robots_verdict"] == "unreachable" or row["platform"] == "unreachable":
            dropped.append(row | {"reason": "unreachable"})
        elif key in seen:
            dropped.append(row | {"reason": f"same page as {seen[key]}"})
        else:
            seen[key] = row["slug"]
            kept.append(row)
    return kept, dropped


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    fetcher = Fetcher()
    seed = read_seed()
    with ThreadPoolExecutor(32) as pool:
        rows = list(pool.map(lambda row: probe(fetcher, row), seed))
    kept, dropped = split_dropped(rows)
    write_csv(OUT, kept, FIELDS)
    write_csv(DROPPED, dropped, [*FIELDS, "reason"])
    print(f"seed {len(seed)}, kept {len(kept)}, dropped {len(dropped)}, 429s {fetcher.throttled}")
    print("platform by role:", sorted(Counter((r["role"], r["platform"]) for r in kept).items()))
    print("dropped:", Counter(r["reason"].split(" as ")[0] for r in dropped))


if __name__ == "__main__":
    main()
