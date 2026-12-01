"""Keyword (gazetteer) pass for upstream mentions: G2, prefilter and labelling queue (PLAN 8.1).

shortcut: a hand-written pilot gazetteer; data/provider_alias.csv replaces it in step 2.1.
"""

import re

# provider slug -> regex alternatives (matched on word boundaries; case-sensitive where the
# lower-case word is ordinary English)
ALIASES: dict[str, tuple[str, ...]] = {
    "amazon-web-services": (
        r"(?i:amazon web services)",
        "AWS",
        "S3",
        "EC2",
        "CloudFront",
        "Route ?53",
        r"(?:us|eu|ap|sa|ca|me|af)-(?:north|south|east|west|central|northeast|southeast)-\d",
    ),
    "google-cloud": (r"(?i:google cloud)", "GCP", "GCS", "BigQuery"),
    "microsoft-azure": ("Azure",),
    "cloudflare": (r"(?i:cloudflare)",),
    "fastly": (r"(?i:fastly)",),
    "akamai": (r"(?i:akamai)",),
    "github": (r"(?i:github)",),
    "gitlab": (r"(?i:gitlab)",),
    "bitbucket": (r"(?i:bitbucket)",),
    "stripe": ("Stripe",),
    "paypal": (r"(?i:paypal)",),
    "twilio": (r"(?i:twilio)",),
    "sendgrid": (r"(?i:sendgrid)",),
    "mailgun": (r"(?i:mailgun)",),
    "auth0": (r"(?i:auth0)",),
    "okta": ("Okta",),
    "datadog": (r"(?i:datadog)",),
    "new-relic": (r"(?i:new relic)",),
    "sentry": ("Sentry",),
    "digitalocean": (r"(?i:digital ?ocean)",),
    "heroku": (r"(?i:heroku)",),
    "vercel": (r"(?i:vercel)",),
    "netlify": (r"(?i:netlify)",),
    "mongodb-cloud": (r"(?i:mongodb atlas)",),
    "snowflake": ("Snowflake",),
    "npm": (r"npm registry",),
    "docker": ("Docker Hub",),
    "openai": (r"(?i:openai)",),
    "anthropic": ("Anthropic",),
}
# phrases that point at an unnamed outside party
GENERIC = (
    r"(?i:upstream|third[- ]party|(?:cloud|hosting|service|infrastructure|network|database|cdn|"
    r"dns) (?:provider|vendor))",
)
_BOUNDED = r"(?<![\w-])(?:{})(?![\w-])"
PATTERNS = {slug: re.compile(_BOUNDED.format("|".join(alts))) for slug, alts in ALIASES.items()}
GENERIC_PATTERN = re.compile(_BOUNDED.format("|".join(GENERIC)))


def named_providers(text: str, poster: str) -> list[str]:
    """Providers other than the poster whose name appears in the text, in slug order."""
    return sorted(
        slug for slug, pattern in PATTERNS.items() if slug != poster and pattern.search(text)
    )


def prefilter(text: str, poster: str) -> bool:
    """True if the text names a provider or points at an unnamed outside party."""
    return bool(named_providers(text, poster)) or GENERIC_PATTERN.search(text) is not None
