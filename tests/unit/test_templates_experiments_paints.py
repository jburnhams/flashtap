"""Unit tests for native Float or Sink and Paint Mixing template generators and builders."""

from __future__ import annotations

import itertools
import random
from collections.abc import Mapping
from typing import Any, cast

import pytest
from strata_python.exercises import floats as material_floats
from strata_python.templates import GeneratorRegistry, Step, Wording, verify_template
from strata_python.templates.verify import strip_answer

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import Mode
from flashtap.templates import build_verification_context, helpers, strip_icon_prefix
from flashtap.templates.families.experiments_paints import (
    BUILDERS,
    DEFAULT_COLOUR_MIX_DATA,
    DEFAULT_EXPERIMENT_DATA,
    GENERATORS,
    ColourMixGenerator,
    ColourMixParams,
    ExperimentGenerator,
    ExperimentParams,
)

MODES = (Mode.PREDICT_FLOAT, Mode.WHICH_FLOATS, Mode.MIX_COLOURS, Mode.MIX_MAKES)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def _has_key_recursive(obj: Any, target: str) -> bool:
    if isinstance(obj, Mapping):
        mapping = cast("Mapping[Any, Any]", obj)
        if target in mapping:
            return True
        return any(_has_key_recursive(v, target) for v in mapping.values())
    if isinstance(obj, (list, tuple)):
        seq = cast("list[Any] | tuple[Any, ...]", obj)
        return any(_has_key_recursive(item, target) for item in seq)
    return False


def test_exports_and_model_properties() -> None:
    assert tuple(BUILDERS) == MODES
    exp_gen = ExperimentGenerator()
    mix_gen = ColourMixGenerator()
    assert exp_gen.ref == "flashtap.experiment"
    assert exp_gen.version == 1
    assert exp_gen.allowed_mechanics == frozenset({"select_one"})
    assert exp_gen.allowed_scoring == frozenset({"option_match"})
    assert mix_gen.ref == "flashtap.colour_mix"
    assert mix_gen.version == 1
    assert mix_gen.allowed_mechanics == frozenset({"mix_paints", "select_one"})
    assert mix_gen.allowed_scoring == frozenset({"verifier_check", "option_match"})
    assert exp_gen.ExtensionsModel is mix_gen.ExtensionsModel
    assert exp_gen.placeholders(ExperimentParams(variant="predict_float"), DEFAULT_EXPERIMENT_DATA) == frozenset(
        {"name", "answer", "answer_name"}
    )
    assert mix_gen.placeholders(ColourMixParams(variant="mix_colours"), DEFAULT_COLOUR_MIX_DATA) == frozenset(
        {"first", "first_cap", "second", "colour"}
    )


@pytest.mark.parametrize("mode", MODES)
def test_verify_template_draft_200_seeds_passes(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, f"{mode.value} failed verification: {report.issues}"
    assert report.issues == []


def test_experiment_data_uses_strata_floats_and_clean_etch_refs() -> None:
    ctx = build_verification_context()
    assert ctx.etch_assets is not None
    exp_gen = ExperimentGenerator()
    params = ExperimentParams(variant="predict_float")
    refs = exp_gen.picture_refs(params, DEFAULT_EXPERIMENT_DATA)
    assert refs == tuple(t.picture for t in DEFAULT_EXPERIMENT_DATA.things)
    assert not any(ref.startswith(("noto:", "lucide:")) for ref in refs)
    assert all(ref in ctx.etch_assets for ref in refs)
    assert all(strip_icon_prefix(item.picture) == item.picture for item in DEFAULT_EXPERIMENT_DATA.things)
    expected_things = {
        "feather": ("feather", True),
        "balloon": ("balloon", True),
        "wood": ("piece of wood", True),
        "duck": ("duck", True),
        "rock": ("rock", False),
        "key": ("key", False),
        "coin": ("coin", False),
        "brick": ("brick", False),
        "sailboat": ("boat", True),
        "candle": ("candle", True),
        "paperclip": ("paperclip", False),
        "gem-stone": ("gem", False),
    }
    assert {t.picture for t in DEFAULT_EXPERIMENT_DATA.things} == set(expected_things)
    for item in DEFAULT_EXPERIMENT_DATA.things:
        want_name, want_floats = expected_things[item.picture]
        assert item.name == want_name
        assert material_floats(item.density, DEFAULT_EXPERIMENT_DATA.fluid_density) is want_floats
    step = Step(label="test", scaffolding="supported", choices=2, params={})
    assert exp_gen.expected_cardinality(params, DEFAULT_EXPERIMENT_DATA, step) == 2
    assert exp_gen.expected_cardinality(ExperimentParams(variant="which_floats"), DEFAULT_EXPERIMENT_DATA, step) is None


def test_experiment_generate_top_none_dict_wording_and_check_contract() -> None:
    ctx = build_verification_context()
    exp_gen = ExperimentGenerator()
    wording = Wording(
        prompt={"default": "Will the {name} float or sink?"},
        say="",
        success={"default": "Yes! The {name} {answer}."},
        wrong={"default": "No, the {name} {answer}."},
        reveal={"default": "The {name} {answer}."},
    )
    step = Step(label="manual", scaffolding="supported", choices=2, params={})
    seen_pictures: set[str] = set()
    for seed in range(120):
        built = exp_gen.generate(
            ctx,
            ExperimentParams(variant="predict_float", top=None),
            DEFAULT_EXPERIMENT_DATA,
            wording,
            step,
            random.Random(seed),
        )
        seen_pictures.update(built.pictures)
        assert built.say == built.prompt
        assert not any(p.startswith(("noto:", "lucide:")) for p in built.pictures)
        wrong = "sinks" if built.answer == "floats" else "floats"
        assert exp_gen.check(built.key, {"option_id": built.answer}).correct is True
        assert exp_gen.check(built.key, {"option": built.answer}).correct is True
        bad = exp_gen.check(built.key, {"option_id": wrong})
        assert bad.correct is False
        assert bad.reason == dx.FLOAT_SINK_SWAPPED
        unknown = exp_gen.check(built.key, {"option_id": "neither"})
        assert unknown.correct is False
        assert unknown.reason is None
    assert seen_pictures == {t.picture for t in DEFAULT_EXPERIMENT_DATA.things}

    # Manual `top=None` for `which_floats` also reaches tricky items.
    which_tpl = BUILDERS[Mode.WHICH_FLOATS](Mode.WHICH_FLOATS)
    seen_which: set[str] = set()
    for seed in range(120):
        built = exp_gen.generate(
            ctx,
            ExperimentParams(variant="which_floats", top=None),
            DEFAULT_EXPERIMENT_DATA,
            which_tpl.wording,
            Step(label="manual", scaffolding="supported", choices=4, params={}),
            random.Random(seed),
        )
        seen_which.add(built.answer or "")
    assert "sailboat" in seen_which
    assert "candle" in seen_which


def test_colour_mix_never_exposes_mixes_and_checks_all_payload_shapes() -> None:
    ctx = build_verification_context()
    mix_gen = ColourMixGenerator()
    tpl = BUILDERS[Mode.MIX_COLOURS](Mode.MIX_COLOURS)

    for step_idx, ids in (
        (0, helpers.PAINT_SETS[helpers.PAINT_PRIMARIES]),
        (1, helpers.PAINT_SETS[helpers.PAINT_WITH_WHITE]),
    ):
        step = tpl.steps[step_idx]
        for seed in range(20):
            legacy = rounds.at_level(Mode.MIX_COLOURS, step_idx, seed)
            built = mix_gen.generate(
                ctx,
                ColourMixParams(variant="mix_colours", top=step_idx),
                DEFAULT_COLOUR_MIX_DATA,
                tpl.wording,
                step,
                random.Random(seed),
            )
            assert not _has_key_recursive(built.stimulus, "mixes")
            assert not _has_key_recursive(strip_answer(built), "mixes")
            assert set(built.stimulus["mixer"]) == {"title", "paints"}

            samples = mix_gen.sample_responses(built, built.key)
            assert len(samples.valid) == 3
            assert len(samples.invalid) == 2
            assert {t.misconception for t in samples.traps} == (
                {dx.ONE_PAINT_RIGHT} if step_idx == 0 else {dx.ONE_PAINT_RIGHT, dx.OTHER_MIX}
            )
            for resp in samples.valid:
                assert mix_gen.check(built.key, resp).correct is True
            for resp in samples.invalid:
                assert mix_gen.check(built.key, resp).correct is False
            for trap in samples.traps:
                verdict = mix_gen.check(built.key, trap.response)
                assert verdict.correct is False
                assert verdict.reason == trap.misconception

            legacy_by_id = {o.id: o for o in legacy.options}
            for a, b in itertools.combinations(sorted(ids), 2):
                lo = legacy_by_id[f"{a}+{b}"]
                for pair in ([a, b], [b, a]):
                    v = mix_gen.check(built.key, {"paints": pair})
                    assert v.correct is lo.correct
                    assert (v.reason or "") == lo.distractor
                for key_name in ("option_id", "option"):
                    v = mix_gen.check(built.key, {key_name: f"{a}+{b}"})
                    assert v.correct is lo.correct
                    assert (v.reason or "") == lo.distractor

            same = mix_gen.check(built.key, {"paints": [ids[0], ids[0]]})
            assert same.correct is False
            assert same.reason == dx.OTHER_MIX
            missing = mix_gen.check(built.key, {"option_id": "invalid+pair"})
            assert missing.correct is False
            assert missing.reason is None


def test_colour_mix_top_none_invalid_top_and_mix_makes_samples() -> None:
    ctx = build_verification_context()
    mix_gen = ColourMixGenerator()
    tpl_mix = BUILDERS[Mode.MIX_COLOURS](Mode.MIX_COLOURS)
    tpl_makes = BUILDERS[Mode.MIX_MAKES](Mode.MIX_MAKES)

    seen_paint_counts: set[int] = set()
    for seed in range(30):
        built = mix_gen.generate(
            ctx,
            ColourMixParams(variant="mix_colours", top=None),
            DEFAULT_COLOUR_MIX_DATA,
            tpl_mix.wording,
            Step(label="manual", scaffolding="supported", choices=None, params={}),
            random.Random(seed),
        )
        seen_paint_counts.add(len(built.stimulus["mixer"]["paints"]))
    assert seen_paint_counts == {3, 4}

    built_makes = mix_gen.generate(
        ctx,
        ColourMixParams(variant="mix_makes", top=1),
        DEFAULT_COLOUR_MIX_DATA,
        tpl_makes.wording,
        Step(label="manual", scaffolding="supported", choices=4, params={}),
        random.Random(7),
    )
    samples = mix_gen.sample_responses(built_makes, built_makes.key)
    assert mix_gen.check(built_makes.key, samples.valid[0]).correct is True
    assert mix_gen.check(built_makes.key, samples.invalid[0]).correct is False
    assert mix_gen.check(built_makes.key, {"option": built_makes.answer}).correct is True

    with pytest.raises(ValueError, match="Unknown paint set"):
        mix_gen.generate(
            ctx,
            ColourMixParams(variant="mix_colours", top=99),
            DEFAULT_COLOUR_MIX_DATA,
            tpl_mix.wording,
            Step(label="bad", scaffolding="supported", choices=None, params={}),
            random.Random(0),
        )
