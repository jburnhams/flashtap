"""The parameters template authoring asked of the phonics, clock and cycle generators."""

from __future__ import annotations

import inspect
import random
from dataclasses import replace
from typing import Any, cast

import pytest
from pydantic import BaseModel, ValidationError
from strata_python.templates import Step, Wording

from flashtap.templates.families import ALL_GENERATORS
from flashtap.templates.families.charts_dates_timekeeping import TimekeepingGenerator
from flashtap.templates.families.maps_cycles import CycleWheelGenerator
from flashtap.templates.families.wave3_phonics import PhonicsBlendGenerator, PhonicsRobotGenerator
from flashtap.templates.own_wording import OwnWording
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


def _built(params: dict[str, Any], wording: Wording | None = None, seed: int = 1) -> Any:
    generator = default_registry().get("flashtap.calculation", 1)
    step = Step.model_construct(id="s", choices=3, params={}, level=0)
    p = generator.ParamsModel.model_validate({"variant": "add"} | params)
    return generator.generate(None, p, generator.DataModel(), wording or Wording(), step, random.Random(seed))


def test_a_template_words_the_tap_for_each_kind_of_mistake_and_keeps_the_explanation() -> None:
    plain = _built({})
    wrong = next(o for o in plain.options if not o.correct)
    built = _built({"wrong_for": {wrong.distractor: "{tapped} is not it. {explain}"}})
    for before, after in zip(plain.options, built.options, strict=True):
        if not before.correct and before.distractor == wrong.distractor:
            assert after.feedback == f"{before.word or before.label} is not it. {before.feedback}"
        else:
            assert after.feedback == before.feedback
    reworded = _built({"use_wording": True}, Wording(wrong="Look again. {explain}"))
    assert reworded.options != plain.options
    assert all(
        after.feedback == f"Look again. {before.feedback}"
        for before, after in zip(plain.options, reworded.options, strict=True)
        if not before.correct
    )


def test_a_template_leaves_out_words_and_kinds_of_mistake() -> None:
    plain = _built({})
    assert _built({"not_words": ["no-such-word"]}) == plain
    wrong = next(o for o in plain.options if not o.correct)
    word = wrong.word or wrong.label
    for seed in range(30):
        built = _built({"not_words": [word]}, seed=seed)
        assert word not in [o.word or o.label for o in built.options]
        spared = _built({"not_mistakes": [wrong.distractor]}, seed=seed)
        assert wrong.distractor not in [o.distractor for o in spared.options]
        assert len(spared.options) == len(plain.options)
    with pytest.raises(ValueError, match="draws"):
        _built({"not_words": [w for o in _many() for w in (o.word or o.label,)]})


def _many() -> list[Any]:
    return [o for seed in range(200) for o in _built({}, seed=seed).options]


def test_a_template_draws_a_word_with_another_picture() -> None:
    generator = default_registry().get("flashtap.particle_state", 1)
    step = Step.model_construct(id="s", choices=3, params={}, level=0)
    data = generator.DataModel()

    def build(params: dict[str, Any]) -> Any:
        return generator.generate(
            None, generator.ParamsModel.model_validate(params), data, Wording(), step, random.Random(1)
        )

    tile = build({}).options[0]
    built = build({"pictures": {(tile.word or tile.label).upper(): "noto:rooster"}})
    assert built.options[0].picture == "rooster"


@pytest.mark.parametrize(
    "params",
    [
        {"wrong_for": {"no_such": "No."}},
        {"wrong_for": {"near_number": "{nonsense}"}},
        {"not_mistakes": ["no_such"]},
        {"pictures": {"cat": "a cat"}},
        {"not_words": [" "]},
    ],
)
def test_a_control_that_would_do_nothing_is_refused(params: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _built(params)


def test_every_mistake_the_generators_write_can_be_named() -> None:
    from flashtap.templates.own_wording import MISTAKES

    written = {"other_place", "dropped_cluster_letter", "wrong_cluster", "wrong_grapheme"}
    written |= {f"misc.english.{n}" for n in ("mirror_letters", "letter_name_for_sound", "added_schwa")}
    assert written <= MISTAKES


class _Params(BaseModel):
    pass


class _Stub:
    """A generator that hands back one round, to reach what no catalogue generator draws together: a picture shown
    above word tiles, one in the stimulus, and a mistake that every one of its wrong tiles is."""

    ref = "flashtap.stub"
    version = 1
    words_itself = False
    ParamsModel = DataModel = ExtensionsModel = _Params
    allowed_mechanics = ("select_one",)
    allowed_scoring = ("all_or_nothing",)
    extra = "kept"

    def __init__(self, built: Any) -> None:
        self.built = built

    def check(self, key: Any, response: Any) -> Any:
        return (key, response)

    def placeholders(self, params: Any, data: Any) -> frozenset[str]:
        return frozenset({"own"})

    def generate(self, *_: Any) -> Any:
        return self.built


def test_the_wrapper_passes_on_and_repictures_what_is_shown() -> None:
    base = _built({})
    old = "star"
    built = replace(base, target_word="chicken", pictures=(old,), stimulus={"show": old, "row": [{"label": "a"}]})
    wrapped = OwnWording(cast(Any, _Stub(built)))
    assert wrapped.extra == "kept"
    assert wrapped.ExtensionsModel is _Params
    assert wrapped.DataModel is _Params
    assert wrapped.allowed_mechanics == ("select_one",)
    assert wrapped.allowed_scoring == ("all_or_nothing",)
    assert wrapped.check({"a": 1}, {}) == ({"a": 1}, {})
    params = wrapped.ParamsModel.model_validate(
        {"pictures": {"chicken": "noto:rooster"}, "use_wording": True, "not_words": ["zzz"]}
    )
    assert "own" in wrapped.placeholders(params, _Params())
    assert "explain" in wrapped.placeholders(params, _Params())
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    drawn = wrapped.generate(cast(Any, None), params, _Params(), Wording(), step, random.Random(1))
    assert drawn.pictures == ("rooster",)
    assert drawn.stimulus["show"] == "rooster"


def test_a_picture_shared_by_a_tile_and_the_target_moves_together() -> None:
    base = _built({})
    first = replace(base.options[0], word="cat", picture="star")
    built = replace(base, options=(first, *base.options[1:]), pictures=("star", "star"), stimulus={})
    wrapped = OwnWording(cast(Any, _Stub(built)))
    params = wrapped.ParamsModel.model_validate({"pictures": {"cat": "noto:rooster"}})
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    drawn = wrapped.generate(cast(Any, None), params, _Params(), Wording(), step, random.Random(1))
    assert drawn.pictures == ("rooster", "rooster")


def test_a_round_with_no_tile_to_spare_for_a_banned_mistake_fails() -> None:
    base = _built({})
    wrong = next(o for o in base.options if not o.correct)
    built = replace(
        base, options=tuple(o if o.correct else replace(o, distractor=wrong.distractor) for o in base.options)
    )
    wrapped = OwnWording(cast(Any, _Stub(built)))
    params = wrapped.ParamsModel.model_validate({"not_mistakes": [wrong.distractor]})
    step = Step.model_construct(id="s", choices=3, params={}, level=0)
    with pytest.raises(ValueError, match="draws"):
        wrapped.generate(cast(Any, None), params, _Params(), Wording(), step, random.Random(1))
