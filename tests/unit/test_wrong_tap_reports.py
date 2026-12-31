"""What a tap says, and what a round shows, for faults found by reading rounds (2026-12-31)."""

from __future__ import annotations

import dataclasses
import random

import pytest
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.templates import Step, VerificationContext, Wording
from strata_python.templates.store import TemplateStore

from flashtap.learners import db as learner_db
from flashtap.learners import models
from flashtap.templates.domains import dates, equations, phonics, timekeeping
from flashtap.templates.nudges import nudged
from flashtap.templates.registry import default_registry
from flashtap.templates.runtime import check_template_response
from tests import _synthetic as syn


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


@pytest.mark.parametrize(
    ("asked", "hint"),
    [
        ("Find three o'clock.", "For o'clock, the long hand points straight up. Then look for the short hand."),
        ("Find half past four.", "For half past, the long hand points straight down. Then look for the short hand."),
        (
            "Find quarter past two.",
            "For quarter past, the long hand points to the right. Then look for the short hand.",
        ),
        ("Find quarter to six.", "For quarter to, the long hand points to the left. Then look for the short hand."),
    ],
)
def test_the_roman_clock_hint_fits_the_time_asked(asked: str, hint: str) -> None:
    built = _build("flashtap.timekeeping", {"mode": "roman_clock", "top": 1}, 0)
    bare = tuple(dataclasses.replace(o, feedback="") for o in built.options)
    out = nudged("roman_clock", dataclasses.replace(built, prompt=asked, say=asked, options=bare))
    wrong = [o.feedback for o in out.options if not o.correct]
    assert wrong
    assert all(f.endswith(hint) for f in wrong)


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


def test_a_sort_drops_a_line_naming_a_thing_not_drawn_and_draws_the_same_pieces() -> None:
    groups = {"flat": ["circle", "square", "triangle"], "solid": ["cube", "cone", "ball"]}
    for seed in range(30):
        plain = _build("flashtap.authored_sort", {"groups": groups}, seed)
        hinted = _build("flashtap.authored_sort", {"groups": groups, "hint": "Look at cubes and circles."}, seed)
        # The hint changes no piece id, so a board already served is marked as it was.
        assert hinted.pieces == plain.pieces
        assert ("miss" in hinted.stimulus) == ({"cube", "circle"} <= {p.word for p in hinted.pieces})


def test_a_sort_hint_saying_what_things_can_do_is_kept() -> None:
    groups = {"round": ["ball", "circle"], "flat": ["square", "can", "cone"]}
    hint = "Look for things that can roll."
    drawn = [_build("flashtap.authored_sort", {"groups": groups, "hint": hint}, seed) for seed in range(30)]
    assert any("can" not in {p.word for p in r.pieces} for r in drawn)
    assert all("miss" in r.stimulus for r in drawn)


def test_a_wrong_pattern_says_a_sentence_and_never_the_code() -> None:
    spec = next(t for t in syn.synthetic_templates_for_all_generators() if t.id == "syn_pattern_continue")
    spec = spec.model_copy(update={"wording": Wording(prompt="Carry it on.", wrong="")})
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            TemplateStore(eng, models.TEMPLATES).save_version(spec, author="human", note="test")
            verdict, extra = check_template_response(eng, spec.id, level=0, seed=7, response={"rows": [["zzz"]]})
        finally:
            eng.dispose()
    assert not verdict.correct
    assert extra["message"].startswith("Not yet. Say the pattern")


def test_a_clock_to_find_is_said_as_well_as_printed() -> None:
    params = {"mode": "clock_hours", "time_set": "hours", "direction": "find"}
    built = _build("flashtap.clock_read", params, 0, wording=Wording(prompt="Find {time}.", say="What time is it?"))
    assert built.say == built.prompt
    assert built.say != "Find {time}."


def test_only_the_words_shown_count_as_giving_the_robot_board() -> None:
    later = Wording(prompt={"a": "Which moves?", "b": "{told}"})
    assert "grid" in _build("flashtap.robot_grid", {"variant": "commands", "drawn": False}, 0, wording=later).stimulus


def test_a_robot_round_to_predict_always_gives_the_moves() -> None:
    built = _build(
        "flashtap.robot_grid", {"variant": "ends", "drawn": False}, 0, wording=Wording(prompt="Where does it stop?")
    )
    assert "The moves are: " in built.prompt
    assert "The moves are: " in built.say
    own = _build(
        "flashtap.robot_grid", {"variant": "ends", "drawn": False}, 0, wording=Wording(prompt="Do {commands}.")
    )
    assert "The moves are" not in own.prompt
    assert "The moves are: " in own.say  # no spoken line of its own, so the moves are all it has to say
    both = _build(
        "flashtap.robot_grid",
        {"variant": "ends", "drawn": False},
        0,
        wording=Wording(prompt="Do {commands}.", say="Where does it stop?"),
    )
    assert "The moves are" not in both.say  # printed and deliberately not said
    said = _build(
        "flashtap.robot_grid",
        {"variant": "ends", "drawn": False},
        0,
        wording=Wording(prompt="Where does it stop?", say="Do {commands}."),
    )
    assert "The moves are: " in said.prompt
    assert "The moves are" not in said.say


def test_a_sort_hint_may_name_an_irregular_plural() -> None:
    groups = {"animal": ["mouse", "dog", "cat"], "thing": ["chair", "cup", "bed"]}
    shown = set()
    for seed in range(30):
        built = _build("flashtap.authored_sort", {"groups": groups, "hint": "Look at the mice."}, seed)
        drawn = "mouse" in {p.word for p in built.pieces}
        assert ("miss" in built.stimulus) == drawn
        shown.add(drawn)
    assert shown == {True, False}
