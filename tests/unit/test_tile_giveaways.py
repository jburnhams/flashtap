"""Round reports where a tile, a caption or the tiles' order gave the answer away, or the two lines of a round differed."""

from __future__ import annotations

import random
from typing import Any

from strata_python.templates import BuiltRound, Step, VerificationContext, Wording

from flashtap.templates.registry import default_registry


def _build(ref: str, params: dict[str, Any], seed: int, wording: Wording | None = None, choices: int = 3) -> BuiltRound:
    generator = default_registry().get(ref, 1)
    return generator.generate(
        VerificationContext(),
        generator.ParamsModel.model_validate(params),
        generator.DataModel(),
        wording or Wording(),
        Step(label="step", scaffolding="independent", choices=choices),
        random.Random(seed),
    )


def test_every_grapheme_sound_tile_is_a_number_and_its_sound_is_only_heard() -> None:
    for seed in range(100):
        built = _build("flashtap.grapheme_sound", {}, seed)
        letter = (built.stimulus or {})["grapheme"]
        assert [o.label for o in built.options] == ["1", "2", "3"]
        assert (built.stimulus or {})["option_pictures"] == {"s_1": "1", "s_2": "2", "s_3": "3"}
        assert [o.id for o in built.options] == ["s_1", "s_2", "s_3"]
        right = next(o for o in built.options if o.correct)
        assert right.id == built.answer
        assert right.word == f"/{letter}/"
        shown = " ".join([built.prompt, built.say, *(o.word + o.feedback for o in built.options)])
        assert letter * 4 not in shown
        assert all(o.word.rstrip(".") in built.say for o in built.options)


def test_tomorrow_over_the_end_of_the_week_has_no_day_numbers() -> None:
    wrapped = numbered = 0
    for seed in range(200):
        built = _build("flashtap.dates", {"mode": "tomorrow", "cue": 1}, seed)
        stimulus = built.stimulus or {}
        today, after = stimulus["show"], "tomorrow" in built.prompt
        if today == ("Sunday" if after else "Monday"):
            wrapped += 1
            assert not stimulus.get("captions")
        else:
            numbered += 1
            assert stimulus["captions"]
    assert wrapped
    assert numbered


def test_a_rhythm_is_printed_and_said_alike_whatever_the_template_says() -> None:
    for wording in (Wording(), Wording(prompt="Copy {told}.", say="Copy it."), Wording(prompt="Copy.", say="{told}")):
        built = _build("flashtap.step_rhythm", {"top": 0}, 3, wording)
        told = ", ".join("tap" if beat == "#" else "rest" for beat in str(built.answer))
        assert told in built.prompt
        assert told in built.say


def test_a_two_tile_word_does_not_keep_its_stem_in_one_place() -> None:
    params = {"answer": "unhappy", "parts": ["un", "happy"]}
    piles = {tuple(p.label for p in _build("flashtap.authored_build", params, seed).pieces) for seed in range(50)}
    assert piles == {("un", "happy"), ("happy", "un")}
