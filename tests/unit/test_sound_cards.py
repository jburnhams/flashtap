"""`flashtap.grapheme_sound` with `graphemes`: digraph cards, answered by a sound heard."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import Step, VerificationContext, Wording

from flashtap.templates.registry import default_registry

CARDS = ("sh", "ch", "th", "oo", "ai", "igh")


def test_the_card_shows_the_letters_and_one_tile_says_their_sound() -> None:
    generator = default_registry().get("flashtap.grapheme_sound", 1)
    params = generator.ParamsModel.model_validate({"graphemes": list(CARDS)})
    step = Step(label="cards", scaffolding="independent", choices=4)
    seen: set[str] = set()
    for seed in range(200):
        built = generator.generate(
            VerificationContext(),
            params,
            generator.DataModel(),
            Wording(),
            step,
            random.Random(seed),
        )
        grapheme = (built.stimulus or {})["show"]
        seen.add(grapheme)
        assert [o.label for o in built.options] == ["1", "2", "3", "4"]
        assert sum(o.correct for o in built.options) == 1
        assert len({o.word for o in built.options}) == 4
        assert all(o.word in built.say for o in built.options)
        assert grapheme not in built.say.split()
        right = next(o for o in built.options if o.correct)
        for o in built.options:
            if not o.correct and grapheme in ("th", "oo"):
                assert {right.word, o.word} != ({"/θ/", "/ð/"} if grapheme == "th" else {"/uː/", "/ʊ/"})
    assert seen == set(CARDS)


@pytest.mark.parametrize(
    ("graphemes", "choices", "match"), [(["sh", "qq"], 2, "qq"), (["sh", "ch"], 3, "allow"), (["sh", "th"], 3, "allow")]
)
def test_graphemes_that_cannot_make_a_round_are_refused(graphemes: list[str], choices: int, match: str) -> None:
    generator = default_registry().get("flashtap.grapheme_sound", 1)
    params = generator.ParamsModel.model_validate({"graphemes": graphemes})
    with pytest.raises(ValueError, match=match):
        generator.generate(
            VerificationContext(),
            params,
            generator.DataModel(),
            Wording(),
            Step(label="cards", scaffolding="independent", choices=choices),
            random.Random(0),
        )


def test_two_spellings_of_one_sound_count_as_one_answer() -> None:
    generator = default_registry().get("flashtap.grapheme_sound", 1)
    params = generator.ParamsModel.model_validate({"graphemes": ["c", "k", "sh"]})
    step = Step(label="cards", scaffolding="independent", choices=2)
    assert generator.expected_cardinality(params, generator.DataModel(), step) == 2  # type: ignore[attr-defined]
