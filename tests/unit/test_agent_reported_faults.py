"""Faults the authoring and review agents reported in generators, each pinned by the round that showed it."""

import random

import pytest
from strata_python.templates import Step, VerificationContext, Wording

from flashtap.templates import default_registry


def _build(ref: str, params: dict[str, object], seed: int, choices: int = 3):
    gen = default_registry().get(ref, 1)
    step = Step(label="s", scaffolding="independent", choices=choices)
    return gen.generate(
        VerificationContext(),
        gen.ParamsModel.model_validate(params),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(seed),
    )


@pytest.mark.parametrize("seed", range(20))
def test_no_generator_crashes_on_a_bound_its_params_allow(seed: int) -> None:
    _build("flashtap.sentence_read", {"max_words": 4}, seed)
    _build("flashtap.phonics_words", {"variant": "tricky_words", "top": 6}, seed)


@pytest.mark.parametrize("seed", range(40))
def test_a_wrong_tile_is_never_something_the_board_shows(seed: int) -> None:
    built = _build("flashtap.phonics_letters", {"variant": "next_letter"}, seed, 4)
    shown = set(str(built.stimulus or {}).split()) | set(str(built.pictures).split())
    words = {o.word for o in built.options if not o.correct}
    assert not words & shown
    changed = _build("flashtap.phonics_blend", {"variant": "change_sound"}, seed, 2)
    given = changed.prompt.split()[1].rstrip(".")
    assert given not in {o.word for o in changed.options}


def test_plural_things_take_are_and_a_counting_prompt_ends_once() -> None:
    prompts = [_build("flashtap.measure_pick", {"kind": "which_balance"}, s, 2).prompt for s in range(40)]
    assert any(p.startswith("The books are heavier") for p in prompts)
    assert not any("books is" in p for p in prompts)
    assert not _build("flashtap.verbal_direction", {}, 0).prompt.endswith("??")
