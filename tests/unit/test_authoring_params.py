"""The parameters template authoring asked of the phonics, clock and cycle generators."""

from __future__ import annotations

import inspect
import random
from typing import Any

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, Wording

from flashtap.templates.families import ALL_GENERATORS
from flashtap.templates.families.charts_dates_timekeeping import TimekeepingGenerator
from flashtap.templates.families.maps_cycles import CycleWheelGenerator
from flashtap.templates.families.wave3_phonics import PhonicsBlendGenerator, PhonicsRobotGenerator
from flashtap.templates.registry import default_registry
from flashtap.templates.track_b import TRACK_B_GENERATORS


def _rounds(generator: Any, params: dict[str, Any], seeds: int = 60) -> list[Any]:
    g = generator()
    p = g.ParamsModel.model_validate(params)
    step = Step.model_construct(id="s", choices=3, params={}, level=0)
    return [g.generate(None, p, g.DataModel(), Wording(), step, random.Random(s)) for s in range(seeds)]


def test_top_bounds_the_sounds_asked_for() -> None:
    for built in _rounds(PhonicsBlendGenerator, {"variant": "sounds_picture", "top": 3}):
        assert int(built.prompt.split()[-2]) <= 3


def test_robot_end_can_claim_the_middle_sound() -> None:
    for built in _rounds(PhonicsRobotGenerator, {"variant": "robot_end", "position": "middle"}):
        assert "in the middle" in built.say
    said = {
        "in the middle" in b.say for b in _rounds(PhonicsRobotGenerator, {"variant": "robot_end", "position": "both"})
    }
    assert said == {True, False}
    with pytest.raises(ValidationError, match="robot_end"):
        _rounds(PhonicsRobotGenerator, {"variant": "robot_talk", "position": "middle"}, 1)


def test_times_can_be_said_with_am_and_pm() -> None:
    rounds = _rounds(TimekeepingGenerator, {"mode": "twenty_four_words", "am_pm": True}, 200)
    words = [o.word for b in rounds for o in b.options]
    assert all(w.endswith(("a.m.", "p.m.", "noon", "midnight")) for w in words)
    with pytest.raises(ValidationError, match="twenty_four_words"):
        _rounds(TimekeepingGenerator, {"mode": "twenty_four", "am_pm": True}, 1)


def test_a_cycle_round_asks_for_the_next_stage_only() -> None:
    params = {"variant": "after", "skill": "science.biology.life_cycles", "noun": "stage"}
    assert all("comes just after" in b.prompt for b in _rounds(CycleWheelGenerator, params, 10))
    with pytest.raises(ValueError, match="the cycles are"):
        _rounds(CycleWheelGenerator, params | {"cycle_id": "frog-ish"}, 1)


def test_any_generator_takes_the_templates_words_when_asked() -> None:
    generator = default_registry().get("flashtap.calculation", 1)
    step = Step.model_construct(id="s", choices=3, params={}, level=0)
    wording = Wording(prompt="Work it out.", wrong="Not {tapped}. Count again.")
    for asked in (False, True):
        params = generator.ParamsModel.model_validate({"variant": "add", "use_wording": asked})
        built = generator.generate(None, params, generator.DataModel(), wording, step, random.Random(1))
        assert (built.prompt == "Work it out.") is asked
        assert all(o.feedback.endswith("Count again.") for o in built.options if not o.correct) is asked


def test_a_generator_that_words_itself_is_not_worded_twice() -> None:
    for generator in (*ALL_GENERATORS, *TRACK_B_GENERATORS):
        calls = "worded(" in inspect.getsource(type(generator).generate)
        assert calls == getattr(generator, "words_itself", False), generator.ref
