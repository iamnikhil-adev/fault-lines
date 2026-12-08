"""Step 2.1: the final service list and the provider aliases (PLAN 3.2).

Inclusion: upstream at least 12 months of machine-readable history, downstream at least 24
months, English text, terms cleared by the builder, robots.txt allowing the history fetch.
Writes data/services.csv and data/provider_alias.csv; commit them before any analysis runs and
record the commit hash in docs/PROGRESS.md.

Usage: python -m analysis.services_final   (DATABASE_URL, after the full load)
Called by `make services` and tests/test_services_final.py.
"""

import csv
import os
import re
from collections.abc import Collection, Iterable, Mapping
from typing import Any

import psycopg

from analysis.keywords import ALIASES
from analysis.language import is_english
from collector.load import DEFAULT_URL
from collector.probe_candidates import ROOT
from collector.probe_history import months_between

MIN_MONTHS = {"upstream": 12, "downstream": 24}
SAMPLE_TEXTS = 400  # incident titles and first updates read per service for the language check
FIELDS = [
    "slug", "name", "role", "category", "status_url", "platform", "months_history",
    "earliest_month", "english_share",
]  # fmt: skip
# gcp: no live feed, its history pages are parsed by collector/gcp_html.py (`make gcp-history`)
COLLECTED = {"statuspage", "gcp"}
REGEX_CHARS = re.compile(r"[\\^$.|?*+()\[\]{}]")


def cleared_slugs(*review_files: str) -> set[str]:
    """Hosts the builder ticked in the terms-review files (lines like `- [x] **slug**`)."""
    out: set[str] = set()
    for path in review_files:
        for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
            match = re.match(r"- \[x\] \*\*([^*]+)\*\*", line)
            if match:
                out.add(match.group(1))
    return out


def decide(
    candidates: Iterable[Mapping[str, str]],
    depth: Mapping[str, Mapping[str, str]],
    cleared: Collection[str],
    english: Mapping[str, tuple[bool | None, float | None]],
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """(included rows, [(slug, reason)] for every candidate that was left out)."""
    included: list[dict[str, Any]] = []
    left_out: list[tuple[str, str]] = []
    for c in candidates:
        slug, role = c["slug"], c["role"]
        if c["platform"] not in COLLECTED:
            left_out.append((slug, f"platform {c['platform']} is not collected (PLAN 3.1)"))
            continue
        d = depth.get(slug)
        months = int(d["months_history"]) if d and d["result"] == "ok" else 0
        if months < MIN_MONTHS[role]:
            left_out.append((slug, f"{months} months of history, {role} needs {MIN_MONTHS[role]}"))
        elif slug not in cleared:
            left_out.append((slug, "terms not cleared by the builder"))
        elif c["robots_verdict"] != "allowed":
            left_out.append((slug, f"robots.txt verdict {c['robots_verdict']}"))
        else:
            verdict, share = english.get(slug, (None, None))
            if verdict is False:
                left_out.append((slug, f"text is not English (function-word share {share:.2f})"))
                continue
            included.append(
                {
                    "slug": slug,
                    "name": c["name"],
                    "role": role,
                    "category": c["category"],
                    "status_url": c["status_url"],
                    "platform": c["platform"],
                    "months_history": months,
                    "earliest_month": d["earliest_month"] if d else "",
                    "english_share": "" if share is None else round(share, 3),
                }  # fmt: skip
            )
    return sorted(included, key=lambda r: r["slug"]), left_out


CASELESS = re.compile(r"^\(\?i:(.*)\)$")


def literal_aliases(slugs: Collection[str]) -> list[tuple[str, str, int]]:
    """(alias, service slug, ignore_case) for each plain-text alias of an included provider.
    `(?i:x)` becomes x matched without case and `a ?b` both spellings; other patterns with
    regular-expression syntax stay in analysis/keywords.py and are not rows of this table."""
    rows = set()
    for slug, aliases in ALIASES.items():
        if slug not in slugs:
            continue
        for alias in aliases:
            caseless = CASELESS.match(alias)
            text = caseless.group(1) if caseless else alias
            for variant in {text.replace(" ?", " "), text.replace(" ?", "")}:
                if not REGEX_CHARS.search(variant):
                    rows.add((variant, slug, int(bool(caseless))))
    return sorted(rows)


def main() -> None:
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    with (ROOT / "data" / "services.candidates.csv").open(encoding="utf-8") as f:
        candidates = list(csv.DictReader(f))
    with (ROOT / "data" / "history_depth.csv").open(encoding="utf-8") as f:
        depth = {r["slug"]: r for r in csv.DictReader(f)}
    cleared = cleared_slugs("docs/terms-review.md", "docs/terms-review-rest.md")
    with psycopg.connect(url) as connection:
        for (
            c
        ) in candidates:  # hosts the Statuspage probe never saw: depth from the loaded incidents
            if c["platform"] in COLLECTED and c["slug"] not in depth:
                row = connection.execute(
                    "select min(created_at), now() from incident where service_slug = %s",
                    (c["slug"],),
                ).fetchone()
                if row and row[0]:
                    first, now = row
                    months = months_between((first.year, first.month), (now.year, now.month))
                    depth[c["slug"]] = {
                        "months_history": str(months),
                        "result": "ok",
                        "earliest_month": f"{first:%Y-%m}",
                    }
        english = {
            slug: is_english(
                row[0]
                for row in connection.execute(
                    "select i.title || ' ' || coalesce(u.body, '') from incident i"
                    " join incident_update u on u.incident_uid = i.uid"
                    " where i.service_slug = %s order by i.created_at limit %s",
                    (slug, SAMPLE_TEXTS),
                )
            )
            for slug in {c["slug"] for c in candidates}
        }
    rows, left_out = decide(candidates, depth, cleared, english)
    with (ROOT / "data" / "services.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    with (ROOT / "data" / "provider_alias.csv").open("w", encoding="utf-8", newline="") as f:
        writer2 = csv.writer(f)
        writer2.writerow(["alias", "service_slug", "ignore_case"])
        writer2.writerows(literal_aliases(ALIASES))  # every upstream named, collected or not
    reasons: dict[str, int] = {}
    for _, reason in left_out:
        key = re.sub(r"\d+", "N", reason).split(" (")[0]
        reasons[key] = reasons.get(key, 0) + 1
    by_role = {role: sum(r["role"] == role for r in rows) for role in MIN_MONTHS}
    print(f"{len(rows)} services included {by_role}; left out by reason: {reasons}")


if __name__ == "__main__":
    main()
