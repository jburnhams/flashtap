"""Unit tests for native Charts, Mirrors & Rhythm template generators and builders."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import (
    EmptyModel,
    GeneratorRegistry,
    Step,
    Wording,
    verify_template,
)

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import Mode
from flashtap.templates import helpers, native_body
from flashtap.templates.families.builds_mirrors_rhythm import (
    GENERATORS,
    ChartBuildGenerator,
    ChartBuildParams,
    StampMirrorGenerator,
    StampMirrorParams,
    StepRhythmGenerator,
    StepRhythmParams,
)
from flashtap.templates.seed import build_verification_context
from tests import _synthetic as syn

FAMILY_MODES = (
    Mode.MAKE_TALLY,
    Mode.MAKE_PICTOGRAM,
    Mode.MAKE_MIRROR,
    Mode.COPY_RHYTHM,
)

BUILDERS = {
    Mode.MAKE_TALLY: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.chart_build",
        params={"kind": "tally"},
        wording=Wording(prompt="Make a tally of {n}.", say="Make a tally of {word_n}.", success="Yes!", wrong="No."),
    ),
    Mode.MAKE_PICTOGRAM: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.chart_build",
        params={"kind": "pictogram"},
        wording=Wording(
            prompt="Make a pictogram: {counts_said}.", say="Make the pictogram.", success="Yes!", wrong="No."
        ),
    ),
    Mode.MAKE_MIRROR: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.stamp_mirror",
        wording=Wording(prompt="Mirror {where}.", say="Mirror {where}.", success="Yes!", wrong="No."),
    ),
    Mode.COPY_RHYTHM: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.step_rhythm",
        wording=Wording(prompt="Copy {told}.", say="Copy {told}.", success="Yes!", wrong="No."),
    ),
}


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def test_exports_and_metadata():
    assert set(BUILDERS) == set(FAMILY_MODES)
    assert {f"{g.ref}@{g.version}" for g in GENERATORS} == {
        "flashtap.chart_build@1",
        "flashtap.stamp_mirror@1",
        "flashtap.step_rhythm@1",
    }
    for gen in GENERATORS:
        assert gen.DataModel is EmptyModel
        assert gen.ExtensionsModel is EmptyModel
        assert gen.allowed_scoring == frozenset({"verifier_check"})
    for mode in FAMILY_MODES:
        tpl = BUILDERS[mode](mode)
        assert not tpl.icon.picture.startswith(("noto:", "lucide:"))
        assert tpl.mechanics.scoring == "verifier_check"


@pytest.mark.parametrize("mode", FAMILY_MODES, ids=lambda m: m.value)
def test_verify_template_draft_passes(mode: Mode):
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    errors = [issue for issue in report.issues if issue.severity == "error"]
    assert report.ok, f"{mode.value} verification errors: {errors}"
    assert not errors


def test_chart_build_generator_contracts():
    gen = ChartBuildGenerator()
    ctx = build_verification_context()
    tpl_tally = BUILDERS[Mode.MAKE_TALLY](Mode.MAKE_TALLY)
    tpl_pic = BUILDERS[Mode.MAKE_PICTOGRAM](Mode.MAKE_PICTOGRAM)

    assert gen.allowed_mechanics == frozenset({"build_chart", "select_one"})
    assert gen.placeholders(ChartBuildParams(kind="tally"), EmptyModel()) == frozenset({"n", "word_n", "counts_said"})

    # top=None matches legacy default range (tally to 30, random pictogram shape).
    built_tally_none = gen.generate(
        ctx,
        ChartBuildParams(kind="tally", top=None),
        EmptyModel(),
        tpl_tally.wording,
        tpl_tally.steps[0],
        random.Random(7),
    )
    assert built_tally_none.stimulus["chart"]["max"] == helpers.TALLY_TO_30
    assert built_tally_none.pictures == ()

    built_pic_none = gen.generate(
        ctx,
        ChartBuildParams(kind="pictogram", top=None),
        EmptyModel(),
        tpl_pic.wording,
        tpl_pic.steps[0],
        random.Random(7),
    )
    assert built_pic_none.stimulus["chart"]["look"] == "pictogram"
    assert built_pic_none.pictures == ()

    # Tally verdicts: exact, off_by_one, gates_counted, arbitrary wrong, missing/extra, invalid inputs.
    tally_key = {"kind": "tally", "answer": "13", "target_counts": [13], "max": 20}
    assert gen.check(tally_key, {"counts": [13]}).correct
    assert gen.check(tally_key, {"option_id": "13"}).correct
    assert gen.check(tally_key, {"option": "13"}).correct
    assert gen.check(tally_key, {"counts": [12]}).reason == dx.NEAR_NUMBER
    assert gen.check(tally_key, {"counts": [5]}).reason == dx.GATES_COUNTED
    assert gen.check(tally_key, {"counts": [9]}).reason == dx.RANDOM
    assert gen.check(tally_key, {"counts": []}).reason == "missing_category"
    assert gen.check(tally_key, {"counts": [13, 1]}).reason == "extra_category"
    assert gen.check(tally_key, {"counts": [True]}).reason == "invalid_counts"
    assert gen.check(tally_key, {"counts": ["nope"]}).reason == "invalid_counts"
    assert gen.check(tally_key, {"option_id": "bad"}).reason == "invalid_counts"
    assert gen.check(tally_key, {"option_id": " "}).reason == "invalid_counts"
    assert gen.check(tally_key, {}).reason == "invalid_counts"

    # Sample responses for tally cover both n >= 5 (gates trap) and n < 5 (no gates trap).
    s_high = gen.sample_responses(built_tally_none, tally_key)
    assert any(t.misconception == dx.GATES_COUNTED for t in s_high.traps)
    s_low = gen.sample_responses(built_tally_none, {"kind": "tally", "answer": "3", "target_counts": [3], "max": 10})
    assert [t.misconception for t in s_low.traps] == [dx.NEAR_NUMBER]

    # Pictogram verdicts: exact, one_row_off, rows_swapped, random, partial score.
    pic_key = {"kind": "pictogram", "answer": "3,1", "target_counts": [3, 1], "max": 5}
    assert gen.check(pic_key, {"counts": [3, 1]}).correct
    assert gen.check(pic_key, {"option_id": "3,1"}).correct
    assert gen.check(pic_key, {"option": "3,1"}).correct
    v_off = gen.check(pic_key, {"counts": [2, 1]})
    assert not v_off.correct
    assert v_off.reason == dx.ONE_ROW_OFF
    assert v_off.score == 0.5
    v_swap = gen.check(pic_key, {"counts": [1, 3]})
    assert not v_swap.correct
    assert v_swap.reason == dx.ROWS_SWAPPED
    assert gen.check(pic_key, {"counts": [5, 5]}).reason == dx.RANDOM
    # Dict wording fallback when variant key is missing.
    dict_wording = Wording(prompt={"other": "Make a tally of {n}."}, say={"other": "Say {word_n}."})
    built_dict = gen.generate(
        ctx, ChartBuildParams(kind="tally", top=10), EmptyModel(), dict_wording, tpl_tally.steps[0], random.Random(1)
    )
    assert built_dict.prompt == f"Make a tally of {built_dict.answer}."


def test_stamp_mirror_generator_contracts():
    gen = StampMirrorGenerator()
    ctx = build_verification_context()
    tpl = BUILDERS[Mode.MAKE_MIRROR](Mode.MAKE_MIRROR)

    assert gen.allowed_mechanics == frozenset({"stamp_grid"})
    assert gen.placeholders(StampMirrorParams(), EmptyModel()) == frozenset({"where"})

    # top=None hits all three steps; find seeds hitting MIRROR_HELPS, FINISH_SMALL, FINISH_LARGE (vertical + horizontal).
    seen_axes: set[str] = set()
    seen_mirror_flag: set[bool] = set()
    for seed in range(60):
        b = gen.generate(ctx, StampMirrorParams(top=None), EmptyModel(), tpl.wording, tpl.steps[0], random.Random(seed))
        seen_axes.add(b.key["axis"])
        seen_mirror_flag.add(b.key["mirror_helps"])
        assert b.pictures == ()
    assert seen_axes == {"vertical", "horizontal"}
    assert seen_mirror_flag == {True, False}

    # Verify check() across all verdict paths on a vertical finish round with asymmetric given half.
    key_finish = {
        "answer": "#..#/.##.",
        "target_grid": [[True, False, False, True], [False, True, True, False]],
        "copied_grid": [[True, False, True, False], [False, True, False, True]],
        "mirror_helps": False,
        "axis": "vertical",
        "rows": 2,
        "columns": 4,
    }
    assert gen.check(key_finish, {"grid": key_finish["target_grid"]}).correct
    assert gen.check(key_finish, {"option_id": "#..#/.##."}).correct
    assert gen.check(key_finish, {"option": "#..#/.##."}).correct
    assert (
        gen.check(key_finish, {"grid": [[True, False, True, False], [False, True, False, True]]}).reason
        == dx.MIRROR_COPIED
    )
    v_asym = gen.check(key_finish, {"grid": [[True, False, False, False], [False, True, True, False]]})
    assert not v_asym.correct
    assert v_asym.reason == dx.ONE_CELL_OFF
    assert v_asym.score > 0.0
    # Finish round with 2 differing cells -> random; mirror_helps round with 2 differing cells -> one_cell_off.
    v_two_finish = gen.check(key_finish, {"grid": [[False, False, False, False], [False, True, True, False]]})
    assert not v_two_finish.correct
    assert v_two_finish.reason == dx.RANDOM
    v_wrong = gen.check(key_finish, {"grid": [[False, True, True, False], [True, False, False, True]]})
    assert not v_wrong.correct
    assert v_wrong.reason == dx.RANDOM
    # Invalid grid payloads & wrong shapes.
    assert gen.check(key_finish, {"grid": [[True]]}).reason == "wrong_shape"
    assert gen.check(key_finish, {"grid": ["not-a-row"]}).reason == "invalid_grid"
    assert gen.check(key_finish, {"option_id": "invalid"}).reason == "invalid_grid"
    assert gen.check(key_finish, {"option_id": ""}).reason == "invalid_grid"
    assert gen.check(key_finish, {}).reason == "invalid_grid"

    # Sample responses: asymmetric finish has mirror_copied trap; symmetric finish and mirror_helps omit it.
    dummy_built = gen.generate(
        ctx, StampMirrorParams(top=helpers.FINISH_SMALL), EmptyModel(), tpl.wording, tpl.steps[1], random.Random(0)
    )
    assert [t.misconception for t in gen.sample_responses(dummy_built, key_finish).traps] == [dx.MIRROR_COPIED]
    key_sym_given = {
        **key_finish,
        "answer": "####/....",
        "target_grid": [[True, True, True, True], [False, False, False, False]],
        "copied_grid": [[True, True, True, True], [False, False, False, False]],
    }
    assert gen.sample_responses(dummy_built, key_sym_given).traps == ()
    key_helps = {**key_finish, "mirror_helps": True}
    assert gen.sample_responses(dummy_built, key_helps).traps == ()
    # Even when mirror_helps is True, submitting copied_grid reports random (not mirror_copied),
    # and a symmetric grid differing by 2 cells reports one_cell_off.
    assert gen.check(key_helps, {"grid": key_finish["copied_grid"]}).reason == dx.RANDOM
    assert (
        gen.check(key_helps, {"grid": [[False, False, False, False], [False, True, True, False]]}).reason
        == dx.ONE_CELL_OFF
    )

    # Exhaustive reason parity against legacy options on tally, pictogram, and mirror.
    specs = {m.value: b(m) for m, b in BUILDERS.items()}
    with native_body.use_template_specs(specs):
        for mode, step_idx, to_resp in (
            (Mode.MAKE_TALLY, 0, lambda oid: {"option_id": oid}),
            (Mode.MAKE_PICTOGRAM, 0, lambda oid: {"option_id": oid}),
            (Mode.MAKE_MIRROR, 0, lambda oid: {"option_id": oid}),
            (Mode.MAKE_MIRROR, 1, lambda oid: {"option_id": oid}),
        ):
            legacy = rounds.at_level(mode, step_idx, 3)
            mtpl = BUILDERS[mode](mode)
            mstep = mtpl.steps[step_idx]
            mgen = next(g for g in GENERATORS if g.ref == mtpl.generator.ref)
            mbuilt = mgen.generate(
                ctx,
                mgen.ParamsModel.model_validate({**mtpl.generator.params, **mstep.params}),
                EmptyModel(),
                mtpl.wording,
                mstep,
                random.Random(3),
            )
            for lo in legacy.options:
                if not lo.correct:
                    assert mgen.check(mbuilt.key, to_resp(lo.id)).reason == lo.distractor

        found_all_empty_fallback = False
        for seed in range(500):
            b = gen.generate(
                ctx,
                StampMirrorParams(top=helpers.MIRROR_HELPS),
                EmptyModel(),
                tpl.wording,
                tpl.steps[0],
                random.Random(seed),
            )
            legacy = rounds.at_level(Mode.MAKE_MIRROR, 0, seed)
            assert b.answer == legacy.answer
            if b.answer == "####/....":
                found_all_empty_fallback = True
        assert found_all_empty_fallback


def test_step_rhythm_generator_contracts():
    gen = StepRhythmGenerator()
    ctx = build_verification_context()
    tpl = BUILDERS[Mode.COPY_RHYTHM](Mode.COPY_RHYTHM)

    assert gen.allowed_mechanics == frozenset({"step_pattern"})
    assert gen.placeholders(StepRhythmParams(), EmptyModel()) == frozenset({"told"})

    # top=None hits all shapes.
    seen_shapes: set[tuple[int, int]] = set()
    for seed in range(40):
        b = gen.generate(ctx, StepRhythmParams(top=None), EmptyModel(), tpl.wording, tpl.steps[0], random.Random(seed))
        seen_shapes.add((b.key["rows"], b.key["steps"]))
        assert b.pictures == ()
    assert seen_shapes == set(helpers.RHYTHM_SHAPES.values())

    # Exhaustive distractor reason parity against legacy options across all 3 levels.
    with native_body.use_template_specs({Mode.COPY_RHYTHM.value: tpl}):
        for level in range(len(tpl.steps)):
            step = tpl.steps[level]
            params = StepRhythmParams.model_validate(step.params)
            for seed in range(15):
                legacy = rounds.at_level(Mode.COPY_RHYTHM, level, seed)
                built = gen.generate(ctx, params, EmptyModel(), tpl.wording, step, random.Random(seed))
                assert built.answer == legacy.answer
                for opt in legacy.options:
                    verdict = gen.check(built.key, {"pattern": opt.id})
                    assert verdict.correct == opt.correct
                    if not opt.correct:
                        assert verdict.reason == opt.distractor
                assert gen.check(built.key, {"option_id": legacy.answer}).correct
                assert gen.check(built.key, {"option": legacy.answer}).correct
                samples = gen.sample_responses(built, built.key)
                assert [t.misconception for t in samples.traps] == [dx.BEAT_MOVED]

    # Invalid patterns and missing payloads.
    key = {"target_pattern": "#.#.", "rows": 1, "steps": 4}
    assert gen.check(key, {"pattern": "invalid"}).reason == "wrong_pattern"
    assert gen.check(key, {"pattern": "#.##.#"}).reason == "wrong_pattern"
    assert gen.check(key, {"pattern": "#.#./#.#."}).reason == "wrong_pattern"
    assert gen.check(key, {"option_id": "abcd"}).reason == "wrong_pattern"
    assert gen.check(key, {}).reason == "wrong_pattern"

    # Dummy Step check isn't coupled to wording formatting.
    assert (
        Step(label="x", scaffolding="independent", params={"top": helpers.RHYTHM_FOUR}).params["top"]
        == helpers.RHYTHM_FOUR
    )
