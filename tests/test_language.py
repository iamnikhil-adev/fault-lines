from analysis.language import MIN_WORDS, function_word_share, is_english

ENGLISH = (
    "We are investigating reports that some customers are unable to log in to the dashboard. "
    "Our engineers have identified the cause and a fix is being deployed to all regions."
)
FRENCH = (
    "Nous enquêtons sur des problèmes de connexion rencontrés par certains clients. "
    "Nos équipes ont identifié la cause et un correctif est en cours de déploiement partout."
)
GERMAN = (
    "Wir untersuchen Berichte über Anmeldeprobleme bei einigen Kunden. Unsere Techniker haben "
    "die Ursache gefunden und eine Korrektur wird gerade in allen Regionen ausgerollt."
)


def test_english_prose_is_recognised_and_other_languages_are_not() -> None:
    assert is_english([ENGLISH])[0] is True
    assert is_english([FRENCH])[0] is False
    assert is_english([GERMAN])[0] is False
    english, french = function_word_share(ENGLISH), function_word_share(FRENCH)
    assert english is not None and french is not None and english > 0.3 > french


def test_short_updates_are_pooled_and_too_little_text_gives_no_verdict() -> None:
    pieces = [
        "We are investigating an issue.",
        "A fix has been deployed to the affected region.",
        "All systems are now operating as normal and we will monitor the situation.",
    ]
    assert is_english(pieces)[0] is True
    assert is_english(["Resolved."]) == (None, None)
    assert MIN_WORDS == 20
