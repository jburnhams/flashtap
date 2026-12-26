"""Unit and verification tests for `flashtap.templates.families.clocks`."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import GeneratorRegistry, Step, Wording, verify_template

from flashtap import rounds
from flashtap.mechanics import Mode
from flashtap.templates import build_verification_context, native_body
from flashtap.templates.families.clocks import (
    GENERATORS,
    ClockReadGenerator,
    ClockReadParams,
    ClockSetGenerator,
    ClockSetParams,
)
from tests import _synthetic as syn

SET_MODES = (
    Mode.SET_HOURS,
    Mode.SET_QUARTERS,
    Mode.SET_FIVES,
    Mode.STATION_HOURS,
    Mode.STATION_QUARTERS,
    Mode.STATION_FIVES,
)
READ_MODES = (
    Mode.CLOCK_HOURS,
    Mode.CLOCK_QUARTERS,
    Mode.CLOCK_FIVES,
    Mode.READ_HOURS,
    Mode.READ_QUARTERS,
    Mode.READ_FIVES,
)
ALL_CLOCK_MODES = (*SET_MODES, *READ_MODES)


def _clock_builder(mode: Mode):
    ts = "hours" if "hours" in mode.value else "quarters" if "quarters" in mode.value else "fives"
    if mode in SET_MODES:
        return syn.synthetic_mode_template(
            mode,
            "flashtap.clock_set",
            params={"mode": mode.value, "time_set": ts, "face": "railway" if "station" in mode.value else "teaching"},
            wording=Wording(prompt="Set {time}.", say="Set {time}.", success="Yes!", wrong="No."),
        )
    direction = "find" if mode.value.startswith("clock_") else "read"
    return syn.synthetic_mode_template(
        mode,
        "flashtap.clock_read",
        params={"mode": mode.value, "time_set": ts, "direction": direction},
        wording=Wording(
            prompt="Find {time}." if direction == "find" else "What time?",
            say="Find {time}." if direction == "find" else "What time?",
            success="Yes {time}",
            wrong="No {option_time}",
            reveal="Was {time}",
        ),
    )


BUILDERS = dict.fromkeys(ALL_CLOCK_MODES, _clock_builder)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def test_exports_cover_all_twelve_clock_modes() -> None:
    assert {g.ref for g in GENERATORS} == {"flashtap.clock_set", "flashtap.clock_read"}
    assert set(BUILDERS) == set(ALL_CLOCK_MODES)


@pytest.mark.parametrize("mode", ALL_CLOCK_MODES)
def test_verify_template_draft_passes(mode: Mode) -> None:
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, _registry(), build_verification_context(), mode="draft", seeds=200)
    assert report.ok, f"{mode.value} failed verification: {[i.model_dump() for i in report.issues]}"
    assert all(not link.skill.startswith("maths.time.") for link in tpl.curriculum.skills)


@pytest.mark.parametrize("mode", SET_MODES)
def test_clock_set_check_matches_every_legacy_option_and_reason(mode: Mode) -> None:
    tpl = BUILDERS[mode](mode)
    gen = ClockSetGenerator()
    ctx = build_verification_context()
    with native_body.use_template_specs({mode.value: tpl}):
        for step_idx, step in enumerate(tpl.steps):
            params = ClockSetParams.model_validate({**tpl.generator.params, **step.params})
            for seed in (0, 1, 7, 42):
                legacy = rounds.at_level(mode, step_idx, seed)
                built = gen.generate(ctx, params, gen.DataModel(), tpl.wording, step, random.Random(seed))
                samples = gen.sample_responses(built, built.key)
                for valid_resp in samples.valid:
                    assert gen.check(built.key, valid_resp).correct is True
                for invalid_resp in samples.invalid:
                    assert gen.check(built.key, invalid_resp).correct is False
                for trap in samples.traps:
                    v = gen.check(built.key, trap.response)
                    assert v.correct is False
                    assert v.reason == trap.misconception
                for lo in legacy.options:
                    h, m = int(lo.id[2:4]), int(lo.id[4:6])
                    for resp in ({"hours": h, "minutes": m}, {"option_id": lo.id}, {"option": lo.id}):
                        v = gen.check(built.key, resp)
                        assert v.correct is lo.correct
                        if not lo.correct:
                            assert v.reason == lo.distractor


def test_clock_set_and_read_edge_branches() -> None:
    ctx = build_verification_context()
    set_gen = ClockSetGenerator()
    assert set_gen.ExtensionsModel().model_dump() == {}
    assert set_gen.placeholders(ClockSetParams(mode="set_hours", time_set="hours"), set_gen.DataModel()) == frozenset(
        {"time", "option_time"}
    )
    set_step = Step(label="step", scaffolding="supported")
    dict_wording = Wording(
        prompt={"default": "Set to {time}."},
        say={"default": "Please set to {time}."},
    )
    built_set = set_gen.generate(
        ctx,
        ClockSetParams(mode="set_hours", time_set="hours", cue=0),
        set_gen.DataModel(),
        dict_wording,
        set_step,
        random.Random(3),
    )
    assert built_set.prompt.startswith("Set to ")
    assert built_set.say.startswith("Please set to ")
    assert built_set.stimulus["clock"]["numbers"] == "none"
    assert set_gen.check(built_set.key, {"hours": 3, "minutes": 7}).reason == "wrong_time"
    assert set_gen.check(built_set.key, {"option_id": "t_9999"}).reason is None
    assert set_gen.check(built_set.key, {}).correct is False
    assert set_gen.check(built_set.key, {}).reason is None

    read_gen = ClockReadGenerator()
    assert read_gen.ExtensionsModel().model_dump() == {}
    assert read_gen.placeholders(
        ClockReadParams(mode="clock_hours", time_set="hours", direction="find"), read_gen.DataModel()
    ) == frozenset({"time", "option_time"})
    read_step = Step(label="step", scaffolding="supported", choices=2)
    read_wording = Wording(
        prompt={"default": "Find {time}."},
        say={"default": "Tap {time}."},
        success="Yes {time}",
        wrong="No {option_time}",
        reveal="Was {time}",
    )
    built_find = read_gen.generate(
        ctx,
        ClockReadParams(mode="clock_hours", time_set="hours", direction="find", top=0, cue=2),
        read_gen.DataModel(),
        read_wording,
        read_step,
        random.Random(5),
    )
    assert built_find.say.startswith("Tap ")
    assert "option_clocks" not in built_find.stimulus
    with native_body.use_template_specs({Mode.CLOCK_HOURS.value: BUILDERS[Mode.CLOCK_HOURS](Mode.CLOCK_HOURS)}):
        legacy_find = rounds.at_level(Mode.CLOCK_HOURS, 0, 5)
    by_id = {o.id: o for o in built_find.options}
    for lo in legacy_find.options:
        assert lo.clock is not None
        got_clock = by_id[lo.id].clock
        assert got_clock is not None
        assert (got_clock.hours, got_clock.minutes) == (lo.clock.hours, lo.clock.minutes)
        assert got_clock.numbers == lo.clock.numbers
    assert read_gen.check(built_find.key, {"option": built_find.answer}).correct is True
    assert read_gen.check(built_find.key, {}).correct is False
    assert read_gen.check(built_find.key, {"option_id": "t_9999"}).reason is None

    built_read = read_gen.generate(
        ctx,
        ClockReadParams(mode="read_hours", time_set="hours", direction="read"),
        read_gen.DataModel(),
        read_wording,
        read_step,
        random.Random(5),
    )
    assert "clock" in built_read.stimulus
    assert "option_clocks" not in built_read.stimulus
    assert all(o.clock is None for o in built_read.options)
    own = ClockReadParams(mode="read_hours", time_set="hours", direction="read", top=0, own_minutes=True)
    for seed in range(20):
        built_own = read_gen.generate(ctx, own, read_gen.DataModel(), read_wording, read_step, random.Random(seed))
        assert all(o.id.endswith("00") for o in built_own.options)


def test_clock_read_honors_manual_choices_when_first_step_omits_count() -> None:
    from flashtap.templates.runtime import build_template_round

    spec = BUILDERS[Mode.CLOCK_HOURS](Mode.CLOCK_HOURS)
    no_count = spec.model_copy(update={"steps": (spec.steps[0].model_copy(update={"choices": None}), *spec.steps[1:])})
    built = build_template_round(None, no_count.id, level=None, choices=4, seed=5, spec_override=no_count)
    assert built.choices == 4
    assert len(built.built.options) == 4
    assert all(o.clock is not None for o in built.built.options)
