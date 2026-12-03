from analysis.fallback import fill, first_named


def test_a_model_answer_that_names_a_provider_is_kept() -> None:
    assert fill("github", "Stripe is down", "acme") == "github"


def test_none_and_unknown_are_filled_from_the_text() -> None:
    assert fill("none", "Cloudflare errors, then AWS recovered", "acme") == "cloudflare"
    assert fill("unknown", "S3 delays", "acme") == "amazon-web-services"


def test_the_poster_and_a_silent_text_stay_as_they_were() -> None:
    assert fill("none", "Cloudflare is down", "cloudflare") == "none"
    assert fill("unknown", "an upstream vendor is slow", "acme") == "unknown"
    assert first_named("nothing here", "acme") is None
