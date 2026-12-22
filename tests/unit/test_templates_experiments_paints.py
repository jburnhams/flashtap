"""Unit tests for native Float or Sink and Paint Mixing template generators (synthetic data only)."""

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
from flashtap.templates import build_verification_context, native_body, strip_icon_prefix
from flashtap.templates.families.experiments_paints import (
    GENERATORS,
    ColourMixData,
    ColourMixGenerator,
    ColourMixParams,
    ExperimentData,
    ExperimentGenerator,
    ExperimentParams,
)
from tests import _synthetic as syn

MODES = (Mode.PREDICT_FLOAT, Mode.WHICH_FLOATS, Mode.MIX_COLOURS, Mode.MIX_MAKES)
EXP_DATA = ExperimentData.model_validate(syn.synthetic_experiment_data())
MIX_DATA = ColourMixData.model_validate(syn.synthetic_colour_mix_data())
BUILDERS = {
    Mode.PREDICT_FLOAT: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.experiment",
        params={"variant": "predict_float"},
        data=syn.synthetic_experiment_data(),
        wording=Wording(prompt="Does {name} float?", say="Does {name} float?", success="Yes!", wrong="No."),
    ),
    Mode.WHICH_FLOATS: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.experiment",
        params={"variant": "which_floats"},
        data=syn.synthetic_experiment_data(),
        wording=Wording(prompt="Which floats?", say="Which floats?", success="Yes! {answer_name}.", wrong="No."),
    ),
    Mode.MIX_COLOURS: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.colour_mix",
        params={"variant": "mix_colours"},
        data=syn.synthetic_colour_mix_data(),
        wording=Wording(prompt="Make {colour}.", say="Make {colour}.", success="Yes!", wrong="No."),
    ),
    Mode.MIX_MAKES: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.colour_mix",
        params={"variant": "mix_makes"},
        data=syn.synthetic_colour_mix_data(),
        wording=Wording(
            prompt="{first_cap} and {second} make?",
            say="{first_cap} and {second} make?",
            success="Yes! {colour}.",
            wrong="No.",
        ),
    ),
}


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
    exp_gen = ExperimentGenerator()
    mix_gen = ColourMixGenerator()
    assert exp_gen.ref == "flashtap.experiment"
    assert exp_gen.allowed_mechanics == frozenset({"select_one"})
    assert exp_gen.allowed_scoring == frozenset({"option_match"})
    assert mix_gen.ref == "flashtap.colour_mix"
    assert mix_gen.allowed_mechanics == frozenset({"mix_paints", "select_one"})
    assert mix_gen.allowed_scoring == frozenset({"verifier_check", "option_match"})
    assert exp_gen.ExtensionsModel is mix_gen.ExtensionsModel
    assert exp_gen.placeholders(ExperimentParams(variant="predict_float"), EXP_DATA) == frozenset(
        {"name", "answer", "answer_name"}
    )
    assert mix_gen.placeholders(ColourMixParams(variant="mix_colours"), MIX_DATA) == frozenset(
        {"first", "first_cap", "second", "colour"}
    )


@pytest.mark.parametrize("mode", MODES)
def test_verify_template_draft_passes(mode: Mode) -> None:
    report = verify_template(BUILDERS[mode](mode), _registry(), build_verification_context(), mode="draft", seeds=50)
    assert report.ok, f"{mode.value} failed verification: {report.issues}"


def test_experiment_data_uses_strata_floats_and_clean_etch_refs() -> None:
    ctx = build_verification_context()
    assert ctx.etch_assets is not None
    exp_gen = ExperimentGenerator()
    params = ExperimentParams(variant="predict_float")
    refs = exp_gen.picture_refs(params, EXP_DATA)
    assert refs == tuple(t.picture for t in EXP_DATA.things)
    assert all(ref in ctx.etch_assets for ref in refs)
    assert all(strip_icon_prefix(item.picture) == item.picture for item in EXP_DATA.things)
    for item in EXP_DATA.things:
        assert material_floats(item.density, EXP_DATA.fluid_density) is (item.density < EXP_DATA.fluid_density)
    step = Step(label="test", scaffolding="supported", choices=2, params={})
    assert exp_gen.expected_cardinality(params, EXP_DATA, step) == 2
    assert exp_gen.expected_cardinality(ExperimentParams(variant="which_floats"), EXP_DATA, step) is None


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
    for seed in range(60):
        built = exp_gen.generate(
            ctx, ExperimentParams(variant="predict_float", top=None), EXP_DATA, wording, step, random.Random(seed)
        )
        seen_pictures.update(built.pictures)
        assert built.say == built.prompt
        wrong = "sinks" if built.answer == "floats" else "floats"
        assert exp_gen.check(built.key, {"option_id": built.answer}).correct is True
        assert exp_gen.check(built.key, {"option": built.answer}).correct is True
        bad = exp_gen.check(built.key, {"option_id": wrong})
        assert bad.correct is False
        assert bad.reason == dx.FLOAT_SINK_SWAPPED
        assert exp_gen.check(built.key, {"option_id": "neither"}).reason is None
    assert seen_pictures == {t.picture for t in EXP_DATA.things}

    which_tpl = BUILDERS[Mode.WHICH_FLOATS](Mode.WHICH_FLOATS)
    seen_which: set[str] = set()
    for seed in range(120):
        built = exp_gen.generate(
            ctx,
            ExperimentParams(variant="which_floats", top=None),
            EXP_DATA,
            which_tpl.wording,
            Step(label="manual", scaffolding="supported", choices=4, params={}),
            random.Random(seed),
        )
        seen_which.add(built.answer or "")
    # Both borderline level-1 items near the fluid density threshold must be reached.
    assert "candle" in seen_which
    assert "sailboat" in seen_which


def test_colour_mix_never_exposes_mixes_and_checks_all_payload_shapes() -> None:
    ctx = build_verification_context()
    mix_gen = ColourMixGenerator()
    tpl = BUILDERS[Mode.MIX_COLOURS](Mode.MIX_COLOURS)

    with native_body.use_template_specs({Mode.MIX_COLOURS.value: tpl}):
        for step_idx in (0, 1):
            ids = MIX_DATA.sets[str(step_idx)]
            for seed in range(15):
                legacy = rounds.at_level(Mode.MIX_COLOURS, step_idx, seed)
                built = mix_gen.generate(
                    ctx,
                    ColourMixParams(variant="mix_colours", top=step_idx),
                    MIX_DATA,
                    tpl.wording,
                    tpl.steps[step_idx],
                    random.Random(seed),
                )
                assert not _has_key_recursive(built.stimulus, "mixes")
                assert not _has_key_recursive(strip_answer(built), "mixes")
                assert set(built.stimulus["mixer"]) == {"title", "paints"}

                samples = mix_gen.sample_responses(built, built.key)
                for resp in samples.valid:
                    assert mix_gen.check(built.key, resp).correct is True
                for resp in samples.invalid:
                    assert mix_gen.check(built.key, resp).correct is False
                expected_traps = {dx.ONE_PAINT_RIGHT} if step_idx == 0 else {dx.ONE_PAINT_RIGHT, dx.OTHER_MIX}
                assert {t.misconception for t in samples.traps} == expected_traps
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

                assert mix_gen.check(built.key, {"paints": [ids[0], ids[0]]}).reason == dx.OTHER_MIX
                assert mix_gen.check(built.key, {"option_id": "invalid+pair"}).reason is None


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
            MIX_DATA,
            tpl_mix.wording,
            Step(label="manual", scaffolding="supported", choices=None, params={}),
            random.Random(seed),
        )
        seen_paint_counts.add(len(built.stimulus["mixer"]["paints"]))
    assert seen_paint_counts == {3, 4}

    built_makes = mix_gen.generate(
        ctx,
        ColourMixParams(variant="mix_makes", top=1),
        MIX_DATA,
        tpl_makes.wording,
        Step(label="manual", scaffolding="supported", choices=3, params={}),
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
            MIX_DATA,
            tpl_mix.wording,
            Step(label="bad", scaffolding="supported", choices=None, params={}),
            random.Random(0),
        )
