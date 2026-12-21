"""Unit, verification, and seed-parity tests for `flashtap.templates.families.charts_dates_timekeeping`."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest
from strata_python.templates import EtchAsset, GeneratorRegistry, Step, VerificationContext, Wording, verify_template
from strata_python.templates.verify import strip_answer

from flashtap import rounds
from flashtap.mechanics import Mode, arranged_right
from flashtap.templates import PARITY_SEEDS, build_verification_context, check_parity
from flashtap.templates.families.charts_dates_timekeeping import (
    BUILDERS,
    GENERATORS,
    ChartsGenerator,
    ChartsParams,
    DatesGenerator,
    DatesParams,
    TimekeepingGenerator,
    TimekeepingParams,
)

CHART_MODES = (
    Mode.TALLY_COUNT,
    Mode.PICTOGRAM_MOST,
    Mode.PICTOGRAM_READ,
    Mode.PICTOGRAM_COUNT,
)
DATE_MODES = (
    Mode.DAYS,
    Mode.MISSING_DAY,
    Mode.TOMORROW,
    Mode.MONTHS,
    Mode.MISSING_MONTH,
)
TIMEKEEPING_MODES = (
    Mode.CLOCK_DIGITS,
    Mode.LATER,
    Mode.HOW_LONG,
    Mode.TIME_FACTS,
    Mode.TWENTY_FOUR,
    Mode.ROMAN_CLOCK,
)
ALL_MODES = (*CHART_MODES, *DATE_MODES, *TIMEKEEPING_MODES)
MONTH_PICTURE_MODES = (Mode.MONTHS, Mode.MISSING_MONTH)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def _ctx_for(mode: Mode) -> VerificationContext:
    ctx = build_verification_context()
    # Temporary shim until seed.py:catalogue_assets() includes dates.MONTH_PICTURES ("noto:heart-with-ribbon").
    if mode in MONTH_PICTURE_MODES and ctx.etch_assets is not None:
        return replace(
            ctx,
            etch_assets={
                **ctx.etch_assets,
                "heart-with-ribbon": EtchAsset(name="heart-with-ribbon", look="early"),
            },
        )
    return ctx


def test_exports_cover_all_fifteen_modes() -> None:
    assert {g.ref for g in GENERATORS} == {"flashtap.charts", "flashtap.dates", "flashtap.timekeeping"}
    assert set(BUILDERS) == set(ALL_MODES)
    assert len(BUILDERS) == 15


@pytest.mark.parametrize("mode", ALL_MODES)
def test_verify_template_draft_passes(mode: Mode) -> None:
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, _registry(), _ctx_for(mode), mode="draft", seeds=200)
    assert report.ok, f"{mode.value} failed verification: {[i.model_dump() for i in report.issues]}"
    assert all(not link.skill.startswith(("maths.data.", "maths.time.")) for link in tpl.curriculum.skills)
    assert not tpl.icon.picture.lower().startswith(("noto:", "lucide:"))


@pytest.mark.parametrize("mode", ALL_MODES)
def test_check_parity_passes_across_golden_seeds(mode: Mode) -> None:
    tpl = BUILDERS[mode](mode)
    report = check_parity(tpl, mode, registry=_registry(), ctx=_ctx_for(mode), seeds=PARITY_SEEDS)
    assert report.ok, f"{mode.value} parity mismatches: {[m.model_dump() for m in report.mismatches]}"
    assert report.verdicts_checked > 0


@pytest.mark.parametrize("mode", ALL_MODES)
def test_blind_stimulus_has_no_answer_leak_or_raw_icon_prefixes(mode: Mode) -> None:
    tpl = BUILDERS[mode](mode)
    reg = _registry()
    gen = reg.get(tpl.generator.ref, tpl.generator.version)
    ctx = _ctx_for(mode)
    for step_idx, step in enumerate(tpl.steps):
        params = gen.ParamsModel.model_validate({**tpl.generator.params, **step.params})
        built = gen.generate(ctx, params, gen.DataModel(), tpl.wording, step, random.Random(step_idx))
        blind = strip_answer(built)
        assert "answer" not in blind
        assert "key" not in blind
        assert "done_feedback" not in blind
        assert "noto:" not in repr(blind).lower()
        assert "lucide:" not in repr(blind).lower()
        for opt in built.options:
            assert opt.label == opt.word
            if opt.picture is not None:
                assert not opt.picture.lower().startswith(("noto:", "lucide:"))


def test_charts_check_and_edge_branches() -> None:
    gen = ChartsGenerator()
    ctx = build_verification_context()
    assert gen.ExtensionsModel().model_dump() == {}
    assert gen.placeholders(ChartsParams(mode="tally_count"), gen.DataModel()) == frozenset()
    step = Step(label="step", scaffolding="supported", choices=3)

    # top=None branches across all chart modes.
    for cm in ("tally_count", "pictogram_most", "pictogram_read", "pictogram_count"):
        built = gen.generate(ctx, ChartsParams(mode=cm), gen.DataModel(), Wording(), step, random.Random(7))
        assert built.answer is not None
        assert gen.check(built.key, {"option_id": built.answer}).correct is True
        assert gen.check(built.key, {"option": built.answer}).correct is True
        assert gen.check(built.key, {"option_id": "__missing__"}).reason is None
        assert gen.check(built.key, {}).correct is False
        wrong = next(o for o in built.options if not o.correct)
        verdict = gen.check(built.key, {"option": wrong.id})
        assert verdict.correct is False
        assert verdict.reason == wrong.distractor


def test_dates_sequence_check_matches_arranged_right_and_edge_branches() -> None:
    gen = DatesGenerator()
    ctx = _ctx_for(Mode.MONTHS)
    assert gen.ExtensionsModel().model_dump() == {}
    assert gen.placeholders(DatesParams(mode="days"), gen.DataModel()) == frozenset()

    for mode in (Mode.DAYS, Mode.MONTHS):
        tpl = BUILDERS[mode](mode)
        for step_idx, step in enumerate(tpl.steps):
            params = DatesParams.model_validate({**tpl.generator.params, **step.params})
            for seed in (0, 1, 13):
                legacy = rounds.at_level(mode, step_idx, seed)
                built = gen.generate(ctx, params, gen.DataModel(), tpl.wording, step, random.Random(seed))
                expected_order = list(built.key["expected_order"])
                canonical = {plc.takes[0]: plc.id for plc in built.places}
                assert arranged_right(legacy, canonical) is True
                assert gen.check(built.key, {"placement": canonical}).correct is True
                assert gen.check(built.key, {"order": expected_order}).correct is True

                # Empty, partial, non-mapping, unknown piece/place, overfilled, and swapped placements.
                assert gen.check(built.key, {}).reason == "missing_placement"
                assert gen.check(built.key, {"placement": {}}).reason == "missing"
                assert gen.check(built.key, {"placement": {"ghost": built.places[0].id}}).reason == (
                    "unknown_piece_or_place"
                )
                assert gen.check(built.key, {"placement": {expected_order[0]: "ghost"}}).reason == (
                    "unknown_piece_or_place"
                )
                overfilled = {**canonical, expected_order[1]: built.places[0].id}
                assert gen.check(built.key, {"placement": overfilled}).reason == "wrong_place"
                reversed_order = list(reversed(expected_order))
                assert gen.check(built.key, {"order": reversed_order}).reason == "reversed"
                swapped_order = [expected_order[1], expected_order[0], *expected_order[2:]]
                assert gen.check(built.key, {"order": swapped_order}).reason == "adjacent_swap"
                reversed_placement = {pid: built.places[i].id for i, pid in enumerate(reversed_order)}
                assert gen.check(built.key, {"placement": reversed_placement}).reason == "reversed"

                samples = gen.sample_responses(built, built.key)
                for valid_resp in samples.valid:
                    assert gen.check(built.key, valid_resp).correct is True
                for invalid_resp in samples.invalid:
                    assert gen.check(built.key, invalid_resp).correct is False
                for trap in samples.traps:
                    verdict = gen.check(built.key, trap.response)
                    assert verdict.correct is False
                    assert verdict.reason == trap.misconception

    # Non-sequence date modes with top=None, cue=None, and option_id / option / sample_responses checks.
    step = Step(label="step", scaffolding="supported", choices=3)
    for dm in ("missing_day", "missing_month", "tomorrow"):
        built = gen.generate(ctx, DatesParams(mode=dm), gen.DataModel(), Wording(), step, random.Random(5))
        assert built.answer is not None
        assert gen.check(built.key, {"option_id": built.answer}).correct is True
        assert gen.check(built.key, {"option": built.answer}).correct is True
        assert gen.check(built.key, {"option_id": "__missing__"}).reason is None
        samples = gen.sample_responses(built, built.key)
        assert gen.check(built.key, samples.valid[0]).correct is True
        assert gen.check(built.key, samples.invalid[0]).correct is False


def test_timekeeping_check_and_edge_branches() -> None:
    gen = TimekeepingGenerator()
    ctx = build_verification_context()
    assert gen.ExtensionsModel().model_dump() == {}
    assert gen.placeholders(TimekeepingParams(mode="clock_digits"), gen.DataModel()) == frozenset()
    step = Step(label="step", scaffolding="supported", choices=4)

    for tm in ("clock_digits", "later", "how_long", "time_facts", "twenty_four", "roman_clock"):
        built = gen.generate(ctx, TimekeepingParams(mode=tm), gen.DataModel(), Wording(), step, random.Random(11))
        assert built.answer is not None
        assert gen.check(built.key, {"option_id": built.answer}).correct is True
        assert gen.check(built.key, {"option": built.answer}).correct is True
        assert gen.check(built.key, {"option_id": "__missing__"}).reason is None
        assert gen.check(built.key, {}).correct is False
        wrong = next(o for o in built.options if not o.correct)
        verdict = gen.check(built.key, {"option": wrong.id})
        assert verdict.correct is False
        assert verdict.reason == wrong.distractor

    # Cover Roman mirror trap and how_long end_time / boundary branches across several seeds.
    seen_reasons: set[str | None] = set()
    for seed in range(20):
        b_rom = gen.generate(
            ctx,
            TimekeepingParams(mode="roman_clock", top=0, cue=1),
            gen.DataModel(),
            Wording(),
            step,
            random.Random(seed),
        )
        seen_reasons.update(o.distractor for o in b_rom.options if not o.correct)
        b_hl = gen.generate(
            ctx, TimekeepingParams(mode="how_long", top=0), gen.DataModel(), Wording(), step, random.Random(seed)
        )
        seen_reasons.update(o.distractor for o in b_hl.options if not o.correct)
    assert "roman_mirror" in seen_reasons
    assert "near_number" in seen_reasons
