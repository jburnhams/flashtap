"""Unit tests and 6-layer verification checks for Robot, Beats, Tones, Mirror & Rhythm templates."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import (
    GeneratorRegistry,
    Step,
    strip_answer,
    verify_template,
)

from flashtap import distractors as dx
from flashtap.mechanics import Mode
from flashtap.templates.families import robot_audio_mirror_rhythm as family
from flashtap.templates.seed import build_verification_context
from tests import _synthetic as syn

ALL_MODES: tuple[Mode, ...] = (
    Mode.STEER_ROBOT,
    Mode.ROBOT_COMMANDS,
    Mode.ROBOT_ENDS,
    Mode.ROBOT_WHERE,
    Mode.TAP_BEAT,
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
    if mode is Mode.TAP_BEAT:
        return syn.synthetic_mode_template(mode, "flashtap.beat_tap", scoring="verifier_check")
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
OPTION_MATCH_MODES: tuple[Mode, ...] = tuple(m for m in ALL_MODES if m is not Mode.TAP_BEAT)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in family.GENERATORS:
        reg.register(gen)
    return reg


def test_exports_cover_all_twelve_modes_with_clean_asset_refs() -> None:
    assert set(BUILDERS) == set(ALL_MODES)
    refs = {f"{gen.ref}@{gen.version}" for gen in family.GENERATORS}
    assert refs == {
        "flashtap.robot_grid@1",
        "flashtap.beat_tap@1",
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


def test_tap_beat_verifier_check_onsets_verdicts_and_edge_cases() -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[Mode.TAP_BEAT](Mode.TAP_BEAT)
    gen = family.BeatTapGenerator()
    data = gen.DataModel.model_validate({})
    step = tpl.steps[0]
    params = gen.ParamsModel.model_validate({"top": 0})
    built = gen.generate(ctx, params, data, tpl.wording, step, random.Random(0))
    assert built.answer == "steady"
    assert gen.expected_cardinality(params, data, step) == 1
    assert gen.check(built.key, {"onsets_ms": [0, 1000, 2000, 3000], "start_ms": 0}).correct is True
    assert gen.check(built.key, {"onsets_ms": [0, 1000, 2000, 3000]}).correct is True
    assert gen.check(built.key, {"onsets_ms": [-400, 600, 1600, 2600], "start_ms": 0}).reason == dx.TAPPED_EARLY
    assert gen.check(built.key, {"onsets_ms": [400, 1400, 2400, 3400], "start_ms": 0}).reason == dx.TAPPED_LATE
    assert gen.check(built.key, {"onsets_ms": [0, 700, 1400, 2100]}).reason == dx.TAPPED_EARLY
    assert gen.check(built.key, {"onsets_ms": [0, 1300, 2600, 3900]}).reason == dx.TAPPED_LATE
    assert gen.check(built.key, {"onsets_ms": [0, 1000], "start_ms": 0}).reason == "too_few"
    assert gen.check(built.key, {"onsets_ms": [0, 1000, 2000, 3000, 4000], "start_ms": 0}).reason == "too_many"
    assert gen.check(built.key, {"onsets_ms": "not-a-list"}).reason == "invalid_onsets"
    assert gen.check(built.key, {"onsets_ms": [True, 1000]}).reason == "invalid_onsets"
    assert gen.check(built.key, {"onsets_ms": [float("nan")]}).reason == "invalid_onsets"
    assert gen.check(built.key, {"onsets_ms": [0, 1000, 2000, 3000], "start_ms": True}).reason == "invalid_onsets"
    assert gen.check(built.key, {"option_id": "steady"}).correct is True
    assert gen.check(built.key, {"option": "steady"}).correct is True
    assert gen.check(built.key, {"option_id": "early"}).reason == dx.TAPPED_EARLY
    assert gen.check(built.key, {"option": "late"}).reason == dx.TAPPED_LATE
    assert gen.check(built.key, {"option_id": "unknown"}).reason is None
    samples = gen.sample_responses(built, built.key)
    assert all(gen.check(built.key, r).correct for r in samples.valid)
    assert all(not gen.check(built.key, r).correct for r in samples.invalid)
    assert all(
        not gen.check(built.key, t.response).correct and gen.check(built.key, t.response).reason == t.misconception
        for t in samples.traps
    )
    assert reg.get("flashtap.beat_tap", 1) is not None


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
    beat_out = family.BeatTapGenerator().generate(
        ctx,
        family.BeatTapParams(top=None),
        empty,
        BUILDERS[Mode.TAP_BEAT](Mode.TAP_BEAT).wording,
        free_step,
        random.Random(3),
    )
    assert beat_out.answer == "steady"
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
    assert (
        family._robot_told(family._RobotShape(3, 3, 2, 1), (0, 0), frozenset({(1, 1)}), (2, 2)).count("is a wall") == 1  # pyright: ignore[reportPrivateUsage]
    )


def test_robot_wrong_runs_and_plan_trapped_edge_cases() -> None:
    shape = family._RobotShape(3, 3, 2, 0)  # pyright: ignore[reportPrivateUsage]
    # First start (0, 0) is walled off at (1, 0) and (0, 1) so open_moves is empty and _robot_plan retries.
    plan_rng = _FixedChoiceRng([(0, 0), (2, 2), "left", "up"])
    start, chosen_walls, prog, end = family._robot_plan(plan_rng, family._RobotShape(3, 3, 2, 2))  # pyright: ignore[reportPrivateUsage]
    assert start == (2, 2)
    assert len(chosen_walls) == 2
    assert len(prog) == 2
    assert end != start

    # Cover want larger than unique slips so the 200-iteration fill loop finishes naturally.
    wrongs = family._robot_wrong_runs(random.Random(0), shape, frozenset(), (1, 1), ("up", "down"), 30)  # pyright: ignore[reportPrivateUsage]
    assert wrongs
    assert len(wrongs) < 30
    assert all(family._robot_run(shape, frozenset(), (1, 1), p) != (1, 1) for p, _ in wrongs)  # pyright: ignore[reportPrivateUsage]

    # Cover zero-wall grid where a slip ends on the same square as right (blocked by edge).
    edge_wrongs = family._robot_wrong_runs(  # pyright: ignore[reportPrivateUsage]
        random.Random(0), family._RobotShape(2, 1, 1, 0), frozenset(), (0, 0), ("right",), 1
    )
    assert edge_wrongs


class _FixedChoiceRng(random.Random):
    """Deterministic helper returning scripted starts before delegating to `random.Random`."""

    def __init__(self, picks: list[object]) -> None:
        super().__init__(0)
        self._picks = list(picks)

    def choice(self, seq: object) -> object:  # type: ignore[override]
        if self._picks:
            first = self._picks[0]
            if isinstance(seq, list) and first in seq:
                return self._picks.pop(0)
        return super().choice(seq)  # type: ignore[arg-type]

    def sample(self, population: object, k: int, *, counts: object = None) -> list[object]:  # type: ignore[override]
        del counts
        items: list[object] = list(population)  # type: ignore[call-overload]
        # On the first attempt, wall off (0,0) so open_moves is empty and _robot_plan retries.
        if k == 2 and (1, 0) in items and (0, 1) in items:
            return [(1, 0), (0, 1)]
        return items[:k]
