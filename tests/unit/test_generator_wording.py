"""A template can word the rounds of a generator that writes its own lines, and the lines authoring rejected read right."""

import random

from strata_python.templates import BuiltOption, BuiltRound, Wording

from flashtap.templates.domains import spelling, timekeeping
from flashtap.templates.nudges import NUDGES
from flashtap.templates.worded import worded


def _built() -> BuiltRound:
    return BuiltRound(
        prompt="Which one?",
        say="Which one?",
        options=(
            BuiltOption(id="a", label="cat", word="cat", correct=True, feedback="Yes!", reveal="cat"),
            BuiltOption(id="b", label="dog", word="dog", correct=False, feedback="No, dog."),
        ),
    )


def test_empty_wording_leaves_the_round_as_the_generator_made_it() -> None:
    assert worded(_built(), Wording()) == _built()


def test_a_templates_lines_replace_the_generators_and_name_the_tiles() -> None:
    got = worded(_built(), Wording(prompt="Find the pet.", success="Yes, {answer}!", wrong="That is a {tapped}."))
    assert (got.prompt, got.say) == ("Find the pet.", "Find the pet.")
    assert [o.feedback for o in got.options] == ["Yes, cat!", "That is a dog."]


def test_a_single_letter_step_draws_no_digraphs() -> None:
    for seed in range(30):
        body = spelling.spell_word(random.Random(seed), 0, spelling.SOUNDS_3, single_letters=True)
        assert all(len(p.word) == 1 for p in body.pieces)


def test_one_wrong_24_hour_time_is_not_always_the_kept_twelve() -> None:
    kinds = {timekeeping._wrong24(random.Random(s), (20, 0), 2)[0][1] for s in range(40)}  # pyright: ignore[reportPrivateUsage]
    assert len(kinds) > 1


def test_a_round_that_is_only_heard_is_not_told_to_look() -> None:
    assert all("Look" not in NUDGES[k] for k in ("same_different", "robot_talk", "robot_r_letters"))
