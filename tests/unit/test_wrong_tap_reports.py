"""What a tap says, and what a round shows, for faults found by reading rounds (2026-12-31)."""

from __future__ import annotations

import random

from strata_python.templates import Step, VerificationContext, Wording

from flashtap.templates.domains import dates, equations, phonics, timekeeping
from flashtap.templates.nudges import nudged
from flashtap.templates.registry import default_registry


def _build(ref: str, params: dict[str, object], seed: int, choices: int = 4, wording: Wording | None = None):
    gen = default_registry().get(ref, 1)
    step = Step(label="s", scaffolding="independent", choices=choices)
    validated = gen.ParamsModel.model_validate(params)
    return gen.generate(
        VerificationContext(), validated, gen.DataModel(), wording or Wording(), step, random.Random(seed)
    )


def test_either_wrong_robot_tap_gives_the_onset_and_not_the_answer() -> None:
    for seed in range(30):
        body = phonics.robot_bits(random.Random(seed), 2)
        wrong = next(o for o in body.options if not o.correct)
        assert "Not yet." in wrong.feedback
        assert ", then " in wrong.feedback
        assert "got it" not in wrong.feedback


def test_a_wrong_date_is_placed_in_the_order_without_naming_the_answer() -> None:
    for seed in range(60):
        for make in (dates.first_month, dates.month_after, dates.today, dates.day_after):
            body = make(random.Random(seed), 4)
            answer = next(o.word for o in body.options if o.correct)
            for o in body.options:
                if not o.correct:
                    placed = o.feedback.removeprefix(f"No, that's {o.word}. ").removesuffix(f" {body.prompt}")
                    assert " comes " in placed
                    assert answer not in placed


def test_a_wrong_pair_says_how_far_apart_it_is() -> None:
    body = equations.ten_apart(random.Random(1), 3)
    for o in body.options:
        if not o.correct:
            low, high = (int(x) for x in o.word.split(" and "))
            assert f"differ by {high - low}" in o.feedback


def test_a_wrong_roman_number_says_which_way_to_look() -> None:
    body = timekeeping.roman_number(random.Random(3), 4)
    target = int(body.answer.removeprefix("n_"))
    for o in body.options:
        if not o.correct:
            assert ("more than" if target > int(o.word) else "less than") in o.feedback


def test_the_roman_clock_hint_fits_the_time_asked() -> None:
    seen = set()
    for seed in range(40):
        built = _build("flashtap.timekeeping", {"mode": "roman_clock", "top": 1}, seed)
        out = nudged("roman_clock", built)
        seen.add(next(o.feedback for o in out.options if not o.correct).split("? ")[-1])
    assert len(seen) > 1


def test_a_clock_round_with_no_wording_still_answers_every_tap_and_names_the_time() -> None:
    params = {"mode": "clock_hours", "time_set": "hours", "direction": "find"}
    built = _build("flashtap.clock_read", params, 0, wording=Wording(prompt="What time is it?"))
    assert built.prompt.startswith("Find ")
    assert built.say == built.prompt
    assert all(o.feedback for o in built.options)


def test_a_robot_round_whose_words_leave_out_the_board_draws_it() -> None:
    for variant in ("commands", "ends"):
        bare = _build("flashtap.robot_grid", {"variant": variant, "drawn": False}, 0)
        assert "grid" in bare.stimulus
        assert all(o.feedback for o in bare.options)
        told = _build("flashtap.robot_grid", {"variant": variant, "drawn": False}, 0, wording=Wording(prompt="{told}"))
        assert "grid" not in told.stimulus


def test_a_heard_choice_with_no_picture_shows_a_speaker_to_tap() -> None:
    params = {"question": "Which?", "answer": "a", "others": ["b"], "hear": "ay"}
    assert _build("flashtap.authored_choice", params, 0).stimulus["show"] == "noto:speaker-high-volume"
    silent = _build("flashtap.authored_choice", {**params, "hear": ""}, 0)
    assert "show" not in silent.stimulus


def test_a_sort_draws_what_its_hint_names_and_drops_a_line_it_cannot_keep() -> None:
    groups = {"flat": ["circle", "square", "triangle"], "solid": ["cube", "cone", "ball"]}
    for seed in range(30):
        built = _build("flashtap.authored_sort", {"groups": groups, "hint": "Look at cubes and circles."}, seed)
        assert {"cube", "circle"} <= {p.word for p in built.pieces}
        assert built.stimulus["miss"]
    hint = "circle square triangle cube cone ball"
    built = _build("flashtap.authored_sort", {"groups": groups, "hint": hint}, 0)
    assert "miss" not in built.stimulus


def test_a_wrong_pattern_says_a_sentence_and_never_the_code() -> None:
    from flashtap.templates.runtime import _PATTERN_WRONG

    assert "wrong_item" not in _PATTERN_WRONG
    assert _PATTERN_WRONG.startswith("Not yet.")
