"""Unit tests and 6-layer verification checks for Robot, Beats, Tones, Mirror & Rhythm templates."""

from __future__ import annotations

import itertools
import random

import pytest
from strata_python.templates import (
    GeneratorRegistry,
    Step,
    strip_answer,
    verify_template,
)

from flashtap.mechanics import Mode
from flashtap.templates.families import robot_audio_mirror_rhythm as family
from flashtap.templates.seed import build_verification_context
from tests import _synthetic as syn

ALL_MODES: tuple[Mode, ...] = (
    Mode.STEER_ROBOT,
    Mode.ROBOT_COMMANDS,
    Mode.ROBOT_ENDS,
    Mode.ROBOT_WHERE,
    Mode.WHICH_STEADY,
    Mode.HEAR_HIGHER,
    Mode.WHICH_HIGHER,
    Mode.HEAR_LOUDER,
    Mode.WHICH_LOUDER,
    Mode.MIRROR_SIDE,
    Mode.WHICH_RHYTHM,
)


def _ramr_builder(mode: Mode):
    if mode is Mode.STEER_ROBOT:
        return syn.synthetic_mode_template(mode, "flashtap.robot_grid", params={"variant": "commands", "drawn": True})
    if mode is Mode.ROBOT_COMMANDS:
        return syn.synthetic_mode_template(mode, "flashtap.robot_grid", params={"variant": "commands", "drawn": False})
    if mode is Mode.ROBOT_ENDS:
        return syn.synthetic_mode_template(mode, "flashtap.robot_grid", params={"variant": "ends", "drawn": True})
    if mode is Mode.ROBOT_WHERE:
        return syn.synthetic_mode_template(mode, "flashtap.robot_grid", params={"variant": "ends", "drawn": False})
    if mode is Mode.WHICH_STEADY:
        return syn.synthetic_mode_template(mode, "flashtap.steady_beat")
    if mode is Mode.HEAR_HIGHER:
        return syn.synthetic_mode_template(mode, "flashtap.tone_compare", params={"kind": "high"})
    if mode is Mode.WHICH_HIGHER:
        return syn.synthetic_mode_template(mode, "flashtap.tone_words", params={"kind": "high"})
    if mode is Mode.HEAR_LOUDER:
        return syn.synthetic_mode_template(mode, "flashtap.tone_compare", params={"kind": "loud"})
    if mode is Mode.WHICH_LOUDER:
        return syn.synthetic_mode_template(mode, "flashtap.tone_words", params={"kind": "loud"})
    if mode is Mode.MIRROR_SIDE:
        return syn.synthetic_mode_template(mode, "flashtap.mirror_side")
    return syn.synthetic_mode_template(mode, "flashtap.which_rhythm")


BUILDERS = dict.fromkeys(ALL_MODES, _ramr_builder)
OPTION_MATCH_MODES: tuple[Mode, ...] = ALL_MODES


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in family.GENERATORS:
        reg.register(gen)
    return reg


def test_exports_cover_all_eleven_modes_with_clean_asset_refs() -> None:
    assert set(BUILDERS) == set(ALL_MODES)
    refs = {f"{gen.ref}@{gen.version}" for gen in family.GENERATORS}
    assert refs == {
        "flashtap.robot_grid@1",
        "flashtap.steady_beat@1",
        "flashtap.tone_compare@1",
        "flashtap.tone_words@1",
        "flashtap.mirror_side@1",
        "flashtap.which_rhythm@1",
    }
    for mode in ALL_MODES:
        tpl = BUILDERS[mode](mode)
        dumped = tpl.model_dump_json().lower()
        assert "noto:" not in dumped
        assert "lucide:" not in dumped


@pytest.mark.parametrize("mode", ALL_MODES)
def test_verify_template_passes_for_every_mode(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)

    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, report.model_dump_json(indent=2)
    assert not [i for i in report.issues if i.severity == "error"]


@pytest.mark.parametrize("mode", ALL_MODES)
def test_blind_stimulus_never_leaks_keys_and_no_raw_icon_prefixes(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    gen = reg.get(tpl.generator.ref, tpl.generator.version)
    data = gen.DataModel.model_validate(tpl.generator.data)
    for step_idx, step in enumerate(tpl.steps):
        params = gen.ParamsModel.model_validate({**tpl.generator.params, **step.params})
        built = gen.generate(ctx, params, data, tpl.wording, step, random.Random(step_idx + 17))
        blind = strip_answer(built)
        assert "answer" not in blind
        assert "key" not in blind
        assert "noto:" not in str(blind).lower()
        assert "lucide:" not in str(blind).lower()
        if mode in OPTION_MATCH_MODES:
            labels = [opt.label for opt in built.options]
            assert len(set(labels)) == len(labels)
            assert all(opt.picture is None for opt in built.options)


def test_option_match_check_accepts_both_payload_keys_and_returns_distractor_reasons() -> None:
    reg = _registry()
    ctx = build_verification_context()
    for mode in OPTION_MATCH_MODES:
        tpl = BUILDERS[mode](mode)
        gen = reg.get(tpl.generator.ref, tpl.generator.version)
        data = gen.DataModel.model_validate(tpl.generator.data)
        step = tpl.steps[-1]
        params = gen.ParamsModel.model_validate({**tpl.generator.params, **step.params})
        built = gen.generate(ctx, params, data, tpl.wording, step, random.Random(11))
        right = next(o for o in built.options if o.correct)
        wrong = next(o for o in built.options if not o.correct)
        assert gen.check(built.key, {"option_id": right.id}).correct is True
        assert gen.check(built.key, {"option": right.id}).correct is True
        assert gen.check(built.key, {"option_id": right.id}).score == 1.0
        bad = gen.check(built.key, {"option": wrong.id})
        assert bad.correct is False
        assert bad.score == 0.0
        assert bad.reason == wrong.distractor
        missing = gen.check(built.key, {})
        assert missing.correct is False
        assert missing.reason is None


def test_expected_cardinality_and_unpinned_top_branches() -> None:
    ctx = build_verification_context()
    tone_cmp = family.ToneCompareGenerator()
    empty = tone_cmp.DataModel.model_validate({})
    step2 = Step(label="two", scaffolding="supported", choices=2)
    step3 = Step(label="three", scaffolding="independent", choices=3)
    free_step = Step(label="free", scaffolding="supported")
    assert tone_cmp.expected_cardinality(family.ToneCompareParams(kind="high", top=0), empty, step2) == 2
    assert tone_cmp.expected_cardinality(family.ToneCompareParams(kind="high", top=2), empty, step3) == 3
    assert tone_cmp.expected_cardinality(family.ToneCompareParams(kind="loud", top=None), empty, step2) == 2
    assert tone_cmp.expected_cardinality(family.ToneCompareParams(kind="loud", top=None), empty, free_step) == 3

    mirror_gen = family.MirrorSideGenerator()
    assert mirror_gen.expected_cardinality(family.MirrorSideParams(top=0), empty, step2) == 2
    assert mirror_gen.expected_cardinality(family.MirrorSideParams(top=1), empty, step3) == 3
    assert mirror_gen.expected_cardinality(family.MirrorSideParams(top=None), empty, step3) is None

    steady_gen = family.SteadyBeatGenerator()
    assert steady_gen.expected_cardinality(family.SteadyBeatParams(), empty, step2) == 2

    # Exercise top=None branches and fallback choices=None across generators.
    tpl_commands = BUILDERS[Mode.ROBOT_COMMANDS](Mode.ROBOT_COMMANDS)
    robot_gen = family.RobotGridGenerator()
    robot_out = robot_gen.generate(
        ctx,
        family.RobotGridParams(variant="commands", drawn=False, top=None),
        empty,
        tpl_commands.wording,
        free_step,
        random.Random(3),
    )
    assert len(robot_out.options) == 2
    tone_out = tone_cmp.generate(
        ctx,
        family.ToneCompareParams(kind="loud", top=None),
        empty,
        BUILDERS[Mode.HEAR_LOUDER](Mode.HEAR_LOUDER).wording,
        free_step,
        random.Random(3),
    )
    assert len(tone_out.options) == 2
    mirror_out = mirror_gen.generate(
        ctx,
        family.MirrorSideParams(top=None),
        empty,
        BUILDERS[Mode.MIRROR_SIDE](Mode.MIRROR_SIDE).wording,
        free_step,
        random.Random(3),
    )
    assert len(mirror_out.options) == 2
    rhythm_out = family.WhichRhythmGenerator().generate(
        ctx,
        family.WhichRhythmParams(top=None),
        empty,
        BUILDERS[Mode.WHICH_RHYTHM](Mode.WHICH_RHYTHM).wording,
        free_step,
        random.Random(3),
    )
    assert len(rhythm_out.options) == 2
    # Exercise dict-valued Wording through the public generate() path.
    dict_wording = tpl_commands.wording.model_copy(update={"prompt": {"default": "Pick the commands."}})
    dict_out = robot_gen.generate(
        ctx,
        family.RobotGridParams(variant="commands", drawn=False, top=0),
        empty,
        dict_wording,
        step2,
        random.Random(3),
    )
    assert dict_out.prompt == "Pick the commands."
    led = tpl_commands.wording.model_copy(update={"lead": ("Told: {told}",)})
    (line,) = robot_gen.generate(
        ctx, family.RobotGridParams(variant="commands", drawn=False, top=0), empty, led, step2, random.Random(3)
    ).lead
    assert line.startswith("Told: ")
    assert len(line) > len("Told: ")  # the robot and its goal are described
    assert "{told}" not in line
    assert (
        family._robot_told(family._RobotShape(3, 3, 2, 1), (0, 0), frozenset({(1, 1)}), (2, 2)).count("is a wall") == 1  # pyright: ignore[reportPrivateUsage]
    )


def test_robot_routes_need_their_walls_and_never_double_back() -> None:
    shape = family._ROBOT_SHAPES[2]  # pyright: ignore[reportPrivateUsage]
    for seed in range(200):
        start, walls, program, end = family._robot_plan(random.Random(seed), shape)  # pyright: ignore[reportPrivateUsage]
        assert family._robot_run(shape, walls, start, program) == end  # pyright: ignore[reportPrivateUsage]
        assert len(program) == shape.moves
        assert family._robot_distances(shape, walls, start)[end] == shape.moves  # pyright: ignore[reportPrivateUsage]
        assert abs(end[0] - start[0]) + abs(end[1] - start[1]) < shape.moves  # the walls make the way round longer
        assert all(family._ROBOT_BACK[a] != b for a, b in itertools.pairwise(program))  # pyright: ignore[reportPrivateUsage]
        wrong = family._robot_wrong_runs(random.Random(seed), shape, walls, start, program, 3)  # pyright: ignore[reportPrivateUsage]
        assert len({p for p, _ in wrong}) == 3
        assert all(len(p) == len(program) and family._robot_run(shape, walls, start, p) != end for p, _ in wrong)  # pyright: ignore[reportPrivateUsage]
