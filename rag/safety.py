"""Output safety for the assistant (PLAN 9, step 5.4): escaped rendering with a link allowlist,
and a regex pass that removes personal names before text is published.

Called by rag/answer.py (every model answer passes `render_safe` before it is cached or shown)
and by the publish step for titles and snippets (`redact_names`).
"""

import html
import re
from collections.abc import Collection
from urllib.parse import urlsplit

IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")  # image markup is a data-exfiltration channel
MD_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]*)\)")
BARE_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+", re.IGNORECASE)
REMOVED = "[link removed]"

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
HANDLE = re.compile(r"(?<![\w@])@[A-Za-z_]\w{2,}")
NAME = r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}"
HONORIFIC = r"\b(?:Mr|Mrs|Ms|Dr|Prof)\.?\s+"
TITLED = re.compile(rf"{HONORIFIC}{NAME}\b|{HONORIFIC}[A-Z][a-z]+\b")
ROLE = re.compile(
    rf"\b(?P<role>engineers?|managers?|spokesperson|CEO|CTO|contacted|reported by|posted by|"
    rf"according to)\s+(?P<name>{NAME})\b"
)


def _host_allowed(url: str, allowed: Collection[str]) -> bool:
    candidate = url if "//" in url else "//" + url
    host = (urlsplit(candidate).hostname or "").lower()
    return any(host == a or host.endswith("." + a) for a in allowed)


def render_safe(text: str, allowed_hosts: Collection[str] = ()) -> str:
    """Plain text that is safe to place in HTML: images and non-allowlisted links are removed,
    then everything is HTML-escaped. Allowlisted links stay as their (escaped) URL text."""
    text = IMAGE.sub("", text)
    text = MD_LINK.sub(
        lambda m: m.group(0) if _host_allowed(m.group(2), allowed_hosts) else m.group(1), text
    )
    text = BARE_URL.sub(
        lambda m: m.group(0) if _host_allowed(m.group(0), allowed_hosts) else REMOVED, text
    )
    return html.escape(text, quote=True)


def redact_names(text: str) -> str:
    """Remove emails, phone numbers, handles, titled names and names after a role word.
    A regex pass, not NER: it errs towards over-removal and is reviewed in H9 (AI-assisted)."""
    text = EMAIL.sub("[email removed]", text)
    # status updates are full of timestamps; an ISO date marks the match as one, not a phone number
    text = PHONE.sub(lambda m: m[0] if ISO_DATE.search(m[0]) else "[phone removed]", text)
    text = HANDLE.sub("[handle removed]", text)
    text = TITLED.sub("[name removed]", text)
    return ROLE.sub(lambda m: f"{m.group('role')} [name removed]", text)
