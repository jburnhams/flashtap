"""`flashtap.spelling_pattern@1` over the pinned spelling-word snapshot."""

from __future__ import annotations

import hashlib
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
        "wander",  # its one other spelling, "wonder", is a real word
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


def _three_choice_groups() -> set[str]:
    return {w.skill for w in spelling_words() if len(wrong_spellings(w)) >= 2}


def test_only_oi_and_ow_stop_at_two_choices() -> None:
    assert set(groups()) - _three_choice_groups() == {"gpc_alt_oi", "gpc_alt_ow"}


@pytest.mark.parametrize(
    ("group", "choices"), [(g, c) for g in groups() for c in (2, 3) if c == 2 or g in _three_choice_groups()]
)
def test_every_group_builds_a_round(group: str, choices: int) -> None:
    gen = SpellingPatternGenerator()
    built = gen.generate(
        build_verification_context(),
        SpellingPatternParams(group=group),
        EmptyModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=choices),
        random.Random(1),
    )
    assert len({o.word for o in built.options}) == choices
    assert gen.check(built.key, {"option": built.answer}).correct
    wrong = next(o.id for o in built.options if not o.correct)
    assert gen.check(built.key, {"option": wrong}).reason == "wrong_spelling"


def test_an_unknown_group_is_refused() -> None:
    with pytest.raises(ValidationError):
        SpellingPatternParams(group="nope")


def test_the_w_of_wor_is_kept() -> None:
    by_word = {w.word: w for w in spelling_words()}
    assert wrong_spellings(by_word["word"]) == ("werd", "wird", "wurd")


def test_the_wrong_tiles_have_all_been_read() -> None:
    """Homophones are excluded by eye, so any change to the candidates must be read again before this moves."""
    tiles = "\n".join(f"{w.id}:{','.join(wrong_spellings(w))}" for w in spelling_words())
    assert (
        hashlib.sha256(tiles.encode()).hexdigest() == "b0e2111605a9d174ca14fc9c4eeb7ce2c7c816f7d74b7cf0dd0cc885dbb7e641"
    )


def test_no_wrong_tile_is_a_word_a_learner_could_rightly_hear_or_read() -> None:
    offered = {w.lower() for word in spelling_words() for w in wrong_spellings(word)}
    assert not offered & {"rode", "cote", "tern", "nee", "toon"}


def test_a_step_can_ask_only_some_spellings() -> None:
    gen = SpellingPatternGenerator()
    for seed in range(20):
        built = gen.generate(
            build_verification_context(),
            SpellingPatternParams(group="gpc_alt_igh", spellings=("igh",)),
            EmptyModel(),
            Wording(),
            Step(label="s", scaffolding="supported", choices=2),
            random.Random(seed),
        )
        assert "igh" in built.answer
    with pytest.raises(ValidationError):
        SpellingPatternParams(group="gpc_alt_igh", spellings=("oa",))
