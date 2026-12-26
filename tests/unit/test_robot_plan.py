"""`flashtap.robot_plan`: make a plan for the robot, mend one, or say where one ends."""

from __future__ import annotations

import random
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from strata_python.exercises import World, run
from strata_python.templates import Step, Wording

from flashtap import distractors as dx
from flashtap.server.app import create_app
from flashtap.templates.registry import default_registry
from flashtap.templates.robot_plan import RobotPlanGenerator, RobotPlanParams
from tests._synthetic import synthetic_template
from tests.unit.test_voice_templates import _saved

STEP = Step.model_validate({"label": "s", "scaffolding": "supported"})
HARD = {"width": 5, "height": 5, "cards": 8, "turns": 3, "walls": 4}


def _build(params: dict[str, Any], seed: int = 1, wording: Wording | None = None):
    gen = default_registry().get("flashtap.robot_plan", 1)
    built = gen.generate(
        None, gen.ParamsModel.model_validate(params), gen.DataModel(), wording or Wording(), STEP, random.Random(seed)
    )
    return gen, built


def _key(variant: str, plan: list[str], goal: tuple[int, int], **more: Any) -> dict[str, Any]:
    """A robot in the bottom left corner of a 4 by 4 grid, facing up."""
    at = {"width": 4, "height": 4, "walls": [], "start": [0, 3], "heading": "north", "limit": 9}
    return {"variant": variant, "plan": plan, "goal": list(goal), **at, **more}


@pytest.mark.parametrize("variant", ["make", "mend", "predict"])
@pytest.mark.parametrize("shape", [{}, {"cards": 5, "turns": 1, "width": 4, "height": 4}, HARD])
def test_every_round_can_be_done_and_its_wrong_answers_are_named(variant: str, shape: dict[str, Any]) -> None:
    for seed in range(60):
        gen, built = _build({"variant": variant, **shape}, seed)
        board = built.stimulus["plan"]
        samples = gen.sample_responses(built, built.key)
        assert all(gen.check(built.key, r).correct for r in samples.valid)
        assert not any(gen.check(built.key, r).correct for r in samples.invalid)
        for trap in samples.traps:
            assert (gen.check(built.key, trap.response).correct, gen.check(built.key, trap.response).reason) == (
                False,
                trap.misconception,
            )
        assert len(board["walls"]) == shape.get("walls", 0)
        assert len(built.key["plan"]) == shape.get("cards", 2)
        # The board is told nothing that would give the round away: what it holds is what it draws.
        if variant == "make":
            assert (board["cards"], "frames" in board) == ([], False)
        if variant == "mend":
            assert sum(a != b for a, b in zip(board["cards"], built.key["plan"], strict=True)) == 1
            assert board["frames"][-1]["position"] != board["goal"]
        if variant == "predict":
            assert "frames" not in board


def test_the_flag_is_sometimes_where_a_plan_ends_and_sometimes_not() -> None:
    ends = [
        (built.key["goal"], list(gen.sample_responses(built, built.key).valid[0]["cell"]))
        for gen, built in (_build({"variant": "predict", "cards": 4, "turns": 1}, seed) for seed in range(60))
    ]
    assert {goal == end for goal, end in ends} == {True, False}


def test_a_step_can_keep_the_robot_facing_up() -> None:
    faces = {
        f: {_build({"variant": "make", "faces": f}, seed)[1].stimulus["plan"]["facing"] for seed in range(40)}
        for f in ("up", "any")
    }
    assert faces == {"up": {"north"}, "any": {"north", "east", "south", "west"}}


def test_any_plan_that_ends_on_the_flag_is_right() -> None:
    gen = RobotPlanGenerator()
    key = _key("make", ["forward", "right", "forward"], (1, 2))
    assert gen.check(key, {"program": ["right", "forward", "left", "forward"]}).correct


@pytest.mark.parametrize(
    ("program", "reason"),
    [
        (["forward", "forward", "right"], dx.TURN_MOVES),  # (1, 1) if the turn moved it too
        (["forward", "forward", "left", "forward"], dx.LEFT_FOR_RIGHT),
        (["forward", "forward", "right", "forward", "forward"], dx.GOES_PAST),
        (["forward"], dx.OFF_COURSE),
        (["right", "forward", "left", "forward"], dx.STOPS_SHORT),
        (["jump"], "not_a_plan"),
        ([], "not_a_plan"),
        (["forward"] * 10, "not_a_plan"),
        ("forward", "not_a_plan"),
        ([["repeat", 1000000, ["forward"]]], "not_a_plan"),
    ],
)
def test_a_plan_that_misses_says_how(program: Any, reason: str) -> None:
    gen = RobotPlanGenerator()
    key = _key("make", ["forward", "forward", "right", "forward"], (1, 1))
    verdict = gen.check(key, {"program": program})
    assert (verdict.correct, verdict.reason) == (False, reason)
    told = gen.board_feedback(key, {"program": program}, verdict, 1)
    assert told["message"]
    assert ("frames" in told) == (reason != "not_a_plan")


@pytest.mark.parametrize(
    ("cell", "reason"),
    [
        ([2, 1], dx.TURN_MOVES),
        ([0, 1], dx.LEFT_FOR_RIGHT),
        ([3, 0], dx.FLAG_TAKEN),
        ([0, 2], dx.STOPS_SHORT),
        ([1, 2], dx.NEXT_SQUARE),
        ([3, 3], dx.RANDOM),
        ([9, 9], "not_a_plan"),
        ([1], "not_a_plan"),
        (["1", "1"], "not_a_plan"),
        (None, "not_a_plan"),
    ],
)
def test_a_wrong_square_says_what_was_misread_and_keeps_the_answer_back(cell: Any, reason: str) -> None:
    gen = RobotPlanGenerator()
    key = _key("predict", ["forward", "forward", "right", "forward"], (3, 0))
    verdict = gen.check(key, {"cell": cell})
    assert (verdict.correct, verdict.reason) == (False, reason)
    first, second = (gen.board_feedback(key, {"cell": cell}, verdict, n) for n in (1, 2))
    assert first["message"]
    assert "frames" not in first
    assert second["frames"][-1] == {"position": [1, 1], "facing": "east"}


@pytest.mark.parametrize(
    "params",
    [
        {"cards": 3, "turns": 3},
        {"cards": 9, "turns": 0},
        {"variant": "dance"},
    ],
)
def test_a_step_that_cannot_be_laid_out_is_refused(params: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        RobotPlanParams.model_validate({"variant": "make", **params})


def test_a_step_no_grid_holds_is_refused_when_drawn() -> None:
    with pytest.raises(ValueError, match="No 5-card plan"):
        _build({"variant": "make", "cards": 5, "turns": 0, "width": 3, "height": 3})


def test_a_template_words_its_own_question() -> None:
    built = _build({"variant": "make"}, wording=Wording(prompt="Help the robot home."))[1]
    assert (built.prompt, built.say) == ("Help the robot home.", "Help the robot home.")


def test_a_check_sends_the_board_the_run_to_draw() -> None:
    made = synthetic_template(
        "plan_round",
        "flashtap.robot_plan",
        params={"variant": "make", "width": 4, "height": 4, "cards": 4, "turns": 1},
        mechanic="sequence",
        scoring="verifier_check",
        area="computing",
    )
    app = create_app()
    with TestClient(app) as c:
        _saved(c, made)
        board = c.get(f"/api/v1/templates/{made.id}/round", params={"seed": 3, "level": 0}).json()["stimulus"]["plan"]
        body = {"seed": 3, "level": 0, "response": {"program": ["left", "left"]}}
        out = c.post(f"/api/v1/templates/{made.id}/check", json=body).json()
        world = World(4, 4, tuple(board["position"]), board["facing"], tuple(board["goal"]))
        assert out["correct"] is False
        assert out["message"]
        assert len(out["frames"]) == 3
        assert out["frames"][-1] == {
            "position": board["position"],
            "facing": run(world, ["left", "left"]).heading,
        }
