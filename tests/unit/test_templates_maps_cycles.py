"""Unit tests for native Maps & Cycles templates (`flashtap.hotspot_map@1`, `flashtap.cycle_wheel@1`)."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import EmptyModel, GeneratorRegistry, Step, Wording, verify_template

from flashtap import content
from flashtap.mechanics import Mode
from flashtap.templates.families.maps_cycles import (
    BUILDERS,
    GENERATORS,
    CycleWheelGenerator,
    CycleWheelParams,
    HotspotMapGenerator,
    HotspotMapParams,
)
from flashtap.templates.parity import PARITY_SEEDS, check_parity
from flashtap.templates.seed import build_verification_context

ALL_MODES: tuple[Mode, ...] = (
    Mode.FIND_COUNTRY,
    Mode.FIND_CONTINENT,
    Mode.WHICH_COUNTRY,
    Mode.WHICH_CONTINENT,
    Mode.SEASONS_RING,
    Mode.LIFE_RING,
    Mode.SEASON_AFTER,
    Mode.STAGE_AFTER,
)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def _interior_point(points: tuple[tuple[float, float], ...]) -> tuple[float, float]:
    """Return a point safely inside a map region polygon."""
    cx = sum(x for x, _ in points) / len(points)
    cy = sum(y for _, y in points) / len(points)
    return (cx, cy)


def test_exports_cover_all_eight_modes() -> None:
    assert tuple(f"{g.ref}@{g.version}" for g in GENERATORS) == (
        "flashtap.hotspot_map@1",
        "flashtap.cycle_wheel@1",
    )
    assert set(BUILDERS) == set(ALL_MODES)


@pytest.mark.parametrize("mode", ALL_MODES)
def test_verify_template_draft_200_seeds(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, report.issues
    assert not [i for i in report.issues if i.severity == "error"]


@pytest.mark.parametrize("mode", ALL_MODES)
def test_check_parity_all_seeds(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = check_parity(tpl, mode, registry=reg, ctx=ctx, seeds=PARITY_SEEDS)
    assert report.ok, report.mismatches
    assert report.verdicts_checked > 0


def test_hotspot_map_generator_contract_and_checks() -> None:
    gen = HotspotMapGenerator()
    ctx = build_verification_context()
    assert gen.DataModel is EmptyModel
    assert gen.ExtensionsModel is EmptyModel
    assert gen.allowed_mechanics == frozenset({"hotspot_tap", "select_one"})
    assert gen.allowed_scoring == frozenset({"option_match"})
    assert gen.placeholders(HotspotMapParams(map_id="uk"), EmptyModel()) == frozenset()
    assert gen.picture_refs(HotspotMapParams(map_id="uk", variant="find"), EmptyModel()) == ("map:uk",)
    assert gen.picture_refs(HotspotMapParams(map_id="uk", variant="which", noun="a country"), EmptyModel()) == ()

    with pytest.raises(ValueError, match="Unknown map"):
        gen.generate(
            ctx,
            HotspotMapParams(map_id="missing"),
            EmptyModel(),
            Wording(),
            Step(label="x", scaffolding="supported"),
            random.Random(0),
        )
    with pytest.raises(ValueError, match="non-empty noun"):
        gen.generate(
            ctx,
            HotspotMapParams(map_id="uk", variant="which", noun="  "),
            EmptyModel(),
            Wording(),
            Step(label="x", scaffolding="supported"),
            random.Random(0),
        )

    built = gen.generate(
        ctx,
        HotspotMapParams(map_id="uk", variant="find"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported", choices=4),
        random.Random(0),
    )
    uk = content.load().maps["uk"]
    target_region = next(r for r in uk.regions if r.id == built.answer)
    other_region = next(r for r in uk.regions if r.id != built.answer)

    assert gen.check(built.key, {"point": _interior_point(target_region.points)}).correct is True
    other_verdict = gen.check(built.key, {"point": list(_interior_point(other_region.points))})
    assert other_verdict.correct is False
    assert other_verdict.reason == f"other:{other_region.id}"
    outside_verdict = gen.check(built.key, {"point": (0.01, 0.01)})
    assert outside_verdict.correct is False
    assert outside_verdict.reason == "outside"

    assert gen.check(built.key, {"option_id": built.answer}).correct is True
    assert gen.check(built.key, {"option": built.answer}).correct is True
    wrong_opt = gen.check(built.key, {"option_id": other_region.id})
    assert wrong_opt.correct is False
    assert wrong_opt.reason == "other_place"
    assert gen.check(built.key, {"option_id": "__unknown__"}).reason is None
    assert gen.check(built.key, {"point": (0.5,)}).correct is False
    assert gen.check(built.key, {}).correct is False

    which = gen.generate(
        ctx,
        HotspotMapParams(map_id="uk", variant="which", noun="a country in the United Kingdom"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported", choices=3),
        random.Random(1),
    )
    assert gen.check(which.key, {"point": (0.5, 0.5)}).correct is False
    assert gen.check(which.key, {"option": which.answer}).correct is True


def test_cycle_wheel_generator_contract_and_checks() -> None:
    gen = CycleWheelGenerator()
    ctx = build_verification_context()
    assert gen.DataModel is EmptyModel
    assert gen.ExtensionsModel is EmptyModel
    assert gen.allowed_mechanics == frozenset({"sequence", "select_one"})
    assert gen.allowed_scoring == frozenset({"arrangement_match", "option_match"})
    assert gen.placeholders(CycleWheelParams(variant="ring", cycle_id="cycle.seasons"), EmptyModel()) == frozenset()

    step = Step(label="x", scaffolding="supported", choices=4)
    with pytest.raises(ValueError, match="Unknown cycle"):
        gen.generate(
            ctx,
            CycleWheelParams(variant="ring", cycle_id="cycle.none"),
            EmptyModel(),
            Wording(),
            step,
            random.Random(0),
        )
    with pytest.raises(ValueError, match="Specify either cycle_id or skill"):
        gen.generate(ctx, CycleWheelParams(variant="ring"), EmptyModel(), Wording(), step, random.Random(0))
    with pytest.raises(ValueError, match="No cycles found"):
        gen.generate(
            ctx, CycleWheelParams(variant="ring", skill="science.none"), EmptyModel(), Wording(), step, random.Random(0)
        )
    with pytest.raises(ValueError, match="non-empty noun"):
        gen.generate(
            ctx,
            CycleWheelParams(variant="after", cycle_id="cycle.seasons", noun=" "),
            EmptyModel(),
            Wording(),
            step,
            random.Random(0),
        )

    ring = gen.generate(
        ctx,
        CycleWheelParams(variant="ring", cycle_id="cycle.seasons"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported"),
        random.Random(0),
    )
    samples = gen.sample_responses(ring, ring.key)
    for valid_resp in samples.valid:
        assert gen.check(ring.key, valid_resp).correct is True
    for invalid_resp in samples.invalid:
        assert gen.check(ring.key, invalid_resp).correct is False

    expected = list(ring.key["expected_order"])
    rev_verdict = gen.check(ring.key, {"order": [expected[0], *reversed(expected[1:])]})
    assert rev_verdict.correct is False
    assert rev_verdict.reason == "reversed"

    assert gen.check(ring.key, {}).reason == "missing_placement"
    assert gen.check(ring.key, {"placement": {"unknown": "second"}}).reason == "unknown_piece_or_place"
    assert gen.check(ring.key, {"placement": {expected[1]: "unknown"}}).reason == "unknown_piece_or_place"
    assert gen.check(ring.key, {"placement": {expected[1]: "second"}}).reason == "missing"
    overcrowded = dict.fromkeys(expected[1:], "second")
    assert gen.check(ring.key, {"placement": overcrowded}).reason == "wrong_place"

    after = gen.generate(
        ctx,
        CycleWheelParams(variant="after", cycle_id="cycle.seasons", noun="season"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported", choices=3),
        random.Random(0),
    )
    after_samples = gen.sample_responses(after, after.key)
    assert gen.check(after.key, after_samples.valid[0]).correct is True
    assert gen.check(after.key, after_samples.invalid[0]).correct is False
