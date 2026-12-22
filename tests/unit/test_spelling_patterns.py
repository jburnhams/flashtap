"""`flashtap.spelling_pattern@1` over the pinned spelling-word snapshot."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import EmptyModel, Step, Wording

from flashtap.templates import build_verification_context
from flashtap.templates.families.spelling_patterns import (
    SpellingPatternGenerator,
    SpellingPatternParams,
    groups,
    respell,
    spelling_words,
    wrong_spellings,
)


def test_every_listed_word_holds_its_spelling_and_has_a_wrong_one() -> None:
    for w in spelling_words():
        assert respell(w.word, w.spelling, w.spelling) == w.word, w.word
    # every other way to write these is heard as a word (way, hare, rite) or is one (trey, try), so they are never asked
    unasked = {w.word for w in spelling_words() if not wrong_spellings(w)}
    assert unasked == {
        "weigh",
        "toe",
        "clue",
        "tree",
        "few",
        "out",
        "air",
        "hair",
        "pair",
        "pear",
        "dear",
        "deer",
        "dodge",
        "write",
        "wrote",
        "wrap",
        "want",
    }


def test_a_capital_stays() -> None:
    assert respell("August", "au", "or") == "Orgust"


def test_split_spellings_go_round_the_consonant() -> None:
    assert respell("cake", "a-e", "ai") == "caik"
    assert respell("rain", "ai", "a-e") == "rane"


def test_other_words_that_sound_the_same_are_never_offered() -> None:
    by_word = {w.word: wrong_spellings(w) for w in spelling_words()}
    for word, homophone in (("meat", "meet"), ("pear", "pare"), ("tail", "tale"), ("eight", "ate"), ("wrap", "rap")):
        assert homophone not in by_word[word]


@pytest.mark.parametrize("group", groups())
def test_every_group_builds_a_round(group: str) -> None:
    gen = SpellingPatternGenerator()
    built = gen.generate(
        build_verification_context(),
        SpellingPatternParams(group=group),
        EmptyModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=2),
        random.Random(1),
    )
    assert len({o.word for o in built.options}) == 2
    assert gen.check(built.key, {"option": built.answer}).correct
    wrong = next(o.id for o in built.options if not o.correct)
    assert gen.check(built.key, {"option": wrong}).reason == "wrong_spelling"


def test_an_unknown_group_is_refused() -> None:
    with pytest.raises(ValidationError):
        SpellingPatternParams(group="nope")


def test_the_w_of_wor_is_kept() -> None:
    by_word = {w.word: w for w in spelling_words()}
    assert wrong_spellings(by_word["word"]) == ("werd", "wird", "wurd")
