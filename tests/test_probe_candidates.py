from collector.probe_candidates import read_seed, split_dropped


def test_seed_is_well_formed_and_unique() -> None:
    rows = read_seed()
    assert len(rows) >= 280
    assert {r["role"] for r in rows} == {"upstream", "downstream"}
    assert len({r["slug"] for r in rows}) == len(rows)
    assert len({r["status_url"] for r in rows}) == len(rows)
    assert all(r["status_url"].startswith("https://") for r in rows)
    assert {"google-cloud", "amazon-web-services"} <= {
        r["slug"] for r in rows if r["role"] == "upstream"
    }


def test_disallowed_unreachable_and_duplicate_pages_are_dropped() -> None:
    def row(slug: str, page_id: str, robots: str = "allowed") -> dict[str, str]:
        return {
            "slug": slug,
            "page_id": page_id,
            "status_url": f"https://{slug}.test",
            "robots_verdict": robots,
            "platform": "statuspage",
        }

    kept, dropped = split_dropped(
        [row("a", "1"), row("b", "1"), row("c", "2", "disallowed"), row("d", "", "unreachable")]
    )
    assert [r["slug"] for r in kept] == ["a"]
    assert [r["reason"] for r in dropped] == [
        "same page as a",
        "robots.txt disallows",
        "unreachable",
    ]
