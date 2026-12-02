"""Collect each pilot host's terms-of-use links into one file for the builder to review.

One request per host (its status page home), robots.txt respected. Fetches no incident data.
Usage: python -m collector.terms_links  (writes docs/terms-review.md; USER_AGENT from .env)
"""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from urllib.parse import urljoin, urlsplit

from collector.backfill import CLOUD_FEEDS, PILOT_OUT, read_csv, select_pilot
from collector.net import Fetcher
from collector.probe_candidates import OUT as CANDIDATES
from collector.probe_candidates import ROOT
from collector.probe_history import OUT as DEPTH

OUT = ROOT / "docs" / "terms-review.md"
LINK = re.compile(r"<a\b[^>]*?href=[\"']([^\"'#][^\"']*)[\"'][^>]*>(.*?)</a>", re.I | re.S)
WORDS = re.compile(r"terms|tos\b|legal|conditions|acceptable use|privacy|policy", re.I)


def terms_links(base: str, html: str) -> list[tuple[str, str]]:
    found: dict[str, str] = {}
    for href, label in LINK.findall(html):
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(label))).strip()
        url = urljoin(base, unescape(href))
        if url.startswith("https://") and (WORDS.search(text) or WORDS.search(urlsplit(url).path)):
            found.setdefault(url, text[:60] or "(no text)")
    return sorted(found.items(), key=lambda kv: ("terms" not in kv[1].lower(), kv[0]))[:4]


def main() -> None:
    candidates = read_csv(CANDIDATES)
    if PILOT_OUT.exists():
        pilot = json.loads(PILOT_OUT.read_text())
    else:
        pilot = select_pilot(candidates, read_csv(DEPTH))
        PILOT_OUT.write_text(json.dumps(pilot, indent=2) + "\n", encoding="utf-8")
    slugs = pilot["upstream"] + pilot["downstream"]
    out, title = OUT, "pilot hosts"
    if sys.argv[1:] == ["--rest"]:  # every other Statuspage host with at least 2 years of history
        done = set(slugs)
        slugs = sorted(
            r["slug"]
            for r in read_csv(DEPTH)
            if r["result"] == "ok" and int(r["months_history"]) >= 24 and r["slug"] not in done
        )
        out, title = OUT.with_name("terms-review-rest.md"), "remaining hosts"
    rows = {r["slug"]: r for r in candidates}
    fetcher = Fetcher()

    def one(slug: str) -> tuple[str, str, list[tuple[str, str]]]:
        row = rows[slug]
        reply = fetcher.get(row["status_url"])
        links = terms_links(reply.url, reply.body.decode("utf-8", "replace")) if reply.ok else []
        return slug, row["status_url"], links

    with ThreadPoolExecutor(16) as pool:
        results = list(pool.map(one, slugs))
    lines = [
        f"# Terms-of-use review ({title})",
        "",
        "PLAN 3.5: terms are checked per host. Tick a host once you have read its terms and are "
        "happy for the collector to fetch its public incident history at 1 request per second. "
        "Strike out any host to drop it. **Nothing beyond each host's home page has been "
        "fetched.** Links are the first matches on the home page, not a legal review.",
        "",
        f"Cloud feeds (no terms link collected here): {', '.join(sorted(CLOUD_FEEDS))}.",
        "",
    ]
    for slug, url, links in sorted(results):
        lines.append(f"- [ ] **{slug}** {url}")
        lines += [f"  - [{label}]({link})" for link, label in links] or ["  - no link found"]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    missing = sum(not links for _, _, links in results)
    print(f"{len(results)} hosts, {missing} without a terms-like link, 429s {fetcher.throttled}")


if __name__ == "__main__":
    main()
