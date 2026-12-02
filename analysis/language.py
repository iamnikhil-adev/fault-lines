"""Is a service's incident text English? (PLAN 3.2 inclusion rule, step 2.1.)

A cheap, dependency-free check: the share of words that are common English function words.
Running English prose is about 40 to 55 percent of these; other languages and code-like text sit
far lower. Called by the step 2.1 service-list builder and tests/test_language.py.
"""

import re
from collections.abc import Iterable

WORDS = re.compile(r"[a-zA-Z']+")
_FUNCTION_TEXT = """
the a an and or but of to in on at for with from by is are was were be been being it its
this that these those we our us you your they their there as not no if so than then when
while after before during has have had will would can could may might should do does did
any all some more most other into out up down over under again also only just now
"""
FUNCTION_WORDS = frozenset(_FUNCTION_TEXT.split())
MIN_WORDS = 20  # fewer words than this is too little text to judge
ENGLISH_SHARE = 0.25  # plain incident text clears this easily; a foreign language does not


def function_word_share(text: str) -> float | None:
    """Share of words that are English function words, or None if there is too little text."""
    words = [w.lower() for w in WORDS.findall(text)]
    if len(words) < MIN_WORDS:
        return None
    return sum(w in FUNCTION_WORDS for w in words) / len(words)


def is_english(
    texts: Iterable[str], threshold: float = ENGLISH_SHARE
) -> tuple[bool | None, float | None]:
    """Judge a service from a sample of its texts, pooled so short updates still count.
    Returns (verdict, share); verdict None when the whole sample is too small to judge."""
    share = function_word_share(" ".join(texts))
    return (None if share is None else share >= threshold), share
