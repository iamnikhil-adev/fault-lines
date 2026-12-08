from analysis.services_final import cleared_slugs, decide, literal_aliases


def cand(
    slug: str, role: str = "downstream", platform: str = "statuspage", robots: str = "allowed"
) -> dict[str, str]:
    return {
        "slug": slug, "name": slug.title(), "role": role, "category": "saas",
        "status_url": f"https://{slug}.test", "platform": platform, "robots_verdict": robots,
    }  # fmt: skip


def depth(months: int, result: str = "ok") -> dict[str, str]:
    return {"result": result, "months_history": str(months), "earliest_month": "2019-01"}


def test_each_inclusion_rule_leaves_out_what_it_should() -> None:
    candidates = [
        cand("good"), cand("shallow"), cand("up-ok", "upstream"), cand("up-short", "upstream"),
        cand("uncleared"), cand("blocked", robots="disallowed"), cand("french"),
        cand("other", platform="instatus"),
    ]  # fmt: skip
    table = {
        "good": depth(60), "shallow": depth(20), "up-ok": depth(13), "up-short": depth(11),
        "uncleared": depth(60), "blocked": depth(60), "french": depth(60), "other": depth(60),
    }  # fmt: skip
    cleared = {"good", "shallow", "up-ok", "up-short", "blocked", "french", "other"}
    english = {"french": (False, 0.02), "good": (True, 0.5), "up-ok": (None, None)}
    rows, left_out = decide(candidates, table, cleared, english)
    assert [r["slug"] for r in rows] == ["good", "up-ok"]  # too little text to judge: kept
    reasons = dict(left_out)
    assert "needs 24" in reasons["shallow"] and "needs 12" in reasons["up-short"]
    assert reasons["uncleared"] == "terms not cleared by the builder"
    assert "robots" in reasons["blocked"] and "not English" in reasons["french"]
    assert "not collected" in reasons["other"]


def test_a_probe_failure_counts_as_no_history() -> None:
    rows, left_out = decide([cand("x")], {"x": depth(99, result="error")}, {"x"}, {})
    assert rows == [] and "0 months" in left_out[0][1]


def test_only_plain_text_aliases_of_included_providers_become_rows() -> None:
    rows = literal_aliases({"amazon-web-services", "cloudflare", "digitalocean"})
    assert ("AWS", "amazon-web-services", 0) in rows
    assert ("cloudflare", "cloudflare", 1) in rows  # (?i:cloudflare)
    assert {("digital ocean", "digitalocean", 1), ("digitalocean", "digitalocean", 1)} <= set(rows)
    assert all(not any(c in alias for c in r"\^$()?|") for alias, _, _ in rows)
    assert not any(slug == "github" for _, slug, _ in rows)  # not in the included set


def test_ticked_hosts_in_the_review_files_are_the_cleared_ones() -> None:
    cleared = cleared_slugs("docs/terms-review.md", "docs/terms-review-rest.md")
    assert len(cleared) == 271 and {"github", "twilio", "hubspot", "google-cloud"} <= cleared


def test_google_cloud_counts_as_collected_but_aws_does_not() -> None:
    rows, left_out = decide(
        [cand("google-cloud", "upstream", "gcp"), cand("amazon-web-services", "upstream", "aws")],
        {"google-cloud": depth(60), "amazon-web-services": depth(60)},
        {"google-cloud", "amazon-web-services"},
        {},
    )
    assert [r["slug"] for r in rows] == ["google-cloud"]
    assert "platform aws" in left_out[0][1]
