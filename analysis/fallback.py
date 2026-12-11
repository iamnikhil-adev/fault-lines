"""The G4 fallback (PLAN 19): the LLM answer, with the gazetteer filling in where it said no.

When the model answers `none` or `unknown` but the text names a provider the gazetteer knows
(other than the poster), the first such mention in the text is taken. On the tune set this lifts
recall from 92.0% to 97.7% and drops precision from 91% to 86%; on dev 90.4% to 92.3% (88.7% to
82.8%). On the sealed test it scored 80.7% recall, 87.1% precision (the LLM alone: 77.1%, 95.5%).
"""

from analysis.keywords import PATTERNS


def first_named(text: str, poster: str) -> str | None:
    """The gazetteer provider (not the poster) mentioned earliest in the text."""
    hits = [
        (m.start(), slug)
        for slug, p in PATTERNS.items()
        if slug != poster and (m := p.search(text))
    ]
    return min(hits)[1] if hits else None


def fill(llm_named: str, text: str, poster: str) -> str:
    if llm_named in ("none", "unknown"):
        return first_named(text, poster) or llm_named
    return llm_named
