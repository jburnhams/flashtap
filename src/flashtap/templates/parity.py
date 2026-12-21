"""Programmatic migration parity verifier comparing a native `RoundTemplate` + `Generator` to `rounds.at_level`."""

from __future__ import annotations

import random
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel
from strata_python.contracts import ApiModel
from strata_python.templates import (
    Generator,
    GeneratorRegistry,
    RoundTemplate,
    VerificationContext,
)

from flashtap import rounds
from flashtap.learners.store import arranged_right
from flashtap.mechanics import Mechanic, Mode, QRole, Round
from flashtap.templates.registry import (
    default_registry,
    legacy_stimulus,
    normalize_show,
    picture_or_none,
    strip_icon_prefix,
)
from flashtap.templates.seed import build_verification_context, canonical_skill

# Matches scripts/spec_parity.py so migrated native templates prove parity across the same golden seeds.
PARITY_SEEDS: tuple[int, ...] = (*range(120), 4096, 77777, 512311, 9999991)


class ParityMismatch(ApiModel):
    step: int | None
    seed: int | None
    field: str
    legacy: str
    template: str


class ParityReport(ApiModel):
    ok: bool
    mode: str
    generator_ref: str
    steps_checked: int
    seeds_per_step: int
    verdicts_checked: int
    mismatches: list[ParityMismatch]


def _norm_id(raw: str) -> str:
    return strip_icon_prefix(raw) if raw.lower().startswith(("noto:", "lucide:")) else raw


def _legacy_option_to_response(mechanic: Mechanic, option_id: str) -> dict[str, Any]:
    if mechanic is Mechanic.SET_CLOCK and option_id.startswith("t_") and len(option_id) == 6:
        return {"hours": int(option_id[2:4]), "minutes": int(option_id[4:6])}
    if mechanic is Mechanic.BUILD_CHART:
        return {"counts": [int(x) for x in option_id.split(",")]}
    if mechanic is Mechanic.STAMP_GRID:
        return {"grid": [[ch == "#" for ch in row] for row in option_id.split("/") if row]}
    if mechanic is Mechanic.MIX_PAINTS:
        return {"paints": sorted(option_id.split("+"))}
    if mechanic is Mechanic.STEP_PATTERN:
        return {"pattern": option_id}
    return {"option_id": option_id}


def _canonical_placement(legacy: Round) -> dict[str, str]:
    placement: dict[str, str] = {}
    used: set[str] = set()
    for plc in legacy.places:
        chosen = [pid for pid in plc.takes if pid not in used][: plc.holds]
        for pid in chosen:
            placement[pid] = plc.id
            used.add(pid)
    return placement


def _check_metadata(
    template: RoundTemplate,
    mode: Mode,
    record: Any,
) -> None:
    tpl = rounds.TEMPLATES[mode]
    want_role = "transfer" if tpl.held_out else "practice"
    if template.role != want_role:
        record(None, None, "role", want_role, template.role)
    want_skills = [(canonical_skill(s), r.value) for s, r in tpl.skills]
    got_skills = [(link.skill, link.role) for link in template.curriculum.skills]
    if got_skills != want_skills:
        record(None, None, "curriculum.skills", repr(want_skills), repr(got_skills))
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    want_transfer = [canonical_skill(primary)] if tpl.held_out else []
    got_transfer = list(template.curriculum.transfer_for)
    if got_transfer != want_transfer:
        record(None, None, "curriculum.transfer_for", repr(want_transfer), repr(got_transfer))
    if len(template.steps) != len(tpl.levels):
        record(None, None, "steps.count", str(len(tpl.levels)), str(len(template.steps)))


def _check_stimulus(
    built: Any,
    legacy: Round,
    mode: Mode,
    step_idx: int,
    seed: int,
    record: Any,
) -> None:
    want_show = normalize_show(legacy.show)
    got_show = str(built.stimulus.get("show", ""))
    if got_show != want_show:
        record(step_idx, seed, "stimulus.show", want_show, got_show)
    want_pic = picture_or_none(legacy.show)
    if want_pic is not None and want_pic not in built.pictures:
        record(step_idx, seed, "pictures", repr((want_pic,)), repr(tuple(built.pictures)))
    want_stim = legacy_stimulus(mode, legacy)
    for key, want_val in want_stim.items():
        if key in ("mode", "mechanic", "show"):
            continue
        if key in built.stimulus and built.stimulus[key] != want_val:
            record(step_idx, seed, f"stimulus.{key}", repr(want_val), repr(built.stimulus[key]))
        elif key not in built.stimulus and "round" not in built.stimulus:
            record(step_idx, seed, f"stimulus.{key}", repr(want_val), "<missing>")


def _check_option_match(
    built: Any,
    legacy: Round,
    gen: Generator,
    step_idx: int,
    seed: int,
    check_reasons: bool,
    record: Any,
) -> int:
    verdicts = 0
    if (built.answer or "") != _norm_id(legacy.answer):
        record(step_idx, seed, "answer", _norm_id(legacy.answer), str(built.answer or ""))
    if len(built.options) != len(legacy.options):
        record(step_idx, seed, "options.count", str(len(legacy.options)), str(len(built.options)))
        return verdicts
    for idx, (bo, lo) in enumerate(zip(built.options, legacy.options, strict=True)):
        want_id = _norm_id(lo.id)
        if bo.id != want_id:
            record(step_idx, seed, f"options[{idx}].id", want_id, bo.id)
        if bo.correct != lo.correct:
            record(step_idx, seed, f"options[{idx}].correct", str(lo.correct), str(bo.correct))
        if bo.word != lo.word:
            record(step_idx, seed, f"options[{idx}].word", lo.word, bo.word)
        if bo.feedback != lo.feedback:
            record(step_idx, seed, f"options[{idx}].feedback", lo.feedback, bo.feedback)
        if (bo.distractor or "") != (lo.distractor or ""):
            record(step_idx, seed, f"options[{idx}].distractor", lo.distractor or "", bo.distractor or "")
        if (bo.reveal or "") != (lo.reveal or ""):
            record(step_idx, seed, f"options[{idx}].reveal", lo.reveal or "", bo.reveal or "")
        if lo.picture.lower().startswith(("noto:", "lucide:")):
            want_pic = strip_icon_prefix(lo.picture)
            if (bo.picture or "") != want_pic:
                record(step_idx, seed, f"options[{idx}].picture", want_pic, bo.picture or "")
        verdict = gen.check(built.key, {"option_id": bo.id})
        verdicts += 1
        if verdict.correct != lo.correct:
            record(step_idx, seed, f"options[{idx}].verdict.correct", str(lo.correct), str(verdict.correct))
        elif check_reasons and not lo.correct and (verdict.reason or "") != (lo.distractor or ""):
            record(step_idx, seed, f"options[{idx}].verdict.reason", lo.distractor or "", verdict.reason or "")
    return verdicts


def _check_arrangement_match(
    built: Any,
    legacy: Round,
    gen: Generator,
    step_idx: int,
    seed: int,
    record: Any,
) -> int:
    verdicts = 0
    if built.done_feedback != legacy.done_feedback:
        record(step_idx, seed, "done_feedback", legacy.done_feedback, built.done_feedback)
    want_pieces = [
        (p.id, p.word, strip_icon_prefix(p.picture) if p.picture.lower().startswith(("noto:", "lucide:")) else None)
        for p in legacy.pieces
    ]
    got_pieces = [(p.id, p.word, p.picture) for p in built.pieces]
    if got_pieces != want_pieces:
        record(step_idx, seed, "pieces", repr(want_pieces), repr(got_pieces))
    want_places = [(p.id, p.word, tuple(p.takes), p.holds) for p in legacy.places]
    got_places = [(p.id, p.word, tuple(p.takes), p.holds) for p in built.places]
    if got_places != want_places:
        record(step_idx, seed, "places", repr(want_places), repr(got_places))
    for label, placement in (("canonical", _canonical_placement(legacy)), ("empty", {})):
        want_ok = arranged_right(legacy, placement)
        got_ok = gen.check(built.key, {"placement": placement}).correct
        verdicts += 1
        if got_ok != want_ok:
            record(step_idx, seed, f"placement.{label}.verdict", str(want_ok), str(got_ok))
    return verdicts


def _check_verifier_match(
    built: Any,
    legacy: Round,
    gen: Generator,
    step_idx: int,
    seed: int,
    record: Any,
) -> int:
    verdicts = 0
    if (built.answer or "") != legacy.answer:
        record(step_idx, seed, "answer", legacy.answer, str(built.answer or ""))
    for lo in legacy.options:
        resp = _legacy_option_to_response(legacy.mechanic, lo.id)
        got = gen.check(built.key, resp)
        verdicts += 1
        if got.correct != lo.correct:
            record(step_idx, seed, f"verdict[{lo.id}]", str(lo.correct), str(got.correct))
    return verdicts


def check_parity(
    template: RoundTemplate,
    mode: Mode,
    *,
    registry: GeneratorRegistry | None = None,
    ctx: VerificationContext | None = None,
    seeds: Sequence[int] = PARITY_SEEDS,
    max_mismatches: int = 25,
    check_reasons: bool = True,
) -> ParityReport:
    """Compare a native `RoundTemplate` + `Generator` seed-for-seed against `rounds.at_level(mode, ...)`."""
    reg = registry or default_registry()
    vctx = ctx or build_verification_context()
    mismatches: list[ParityMismatch] = []
    verdicts = 0

    def record(step: int | None, seed: int | None, field: str, legacy_val: str, tpl_val: str) -> None:
        if len(mismatches) < max_mismatches:
            mismatches.append(ParityMismatch(step=step, seed=seed, field=field, legacy=legacy_val, template=tpl_val))

    _check_metadata(template, mode, record)
    gen = reg.get(template.generator.ref, template.generator.version)
    data_model: BaseModel = gen.DataModel.model_validate(template.generator.data)
    tpl = rounds.TEMPLATES[mode]
    steps_to_check = min(len(template.steps), len(tpl.levels))
    scoring = template.mechanics.scoring

    for step_idx in range(steps_to_check):
        if len(mismatches) >= max_mismatches:
            break
        step = template.steps[step_idx]
        lv = tpl.levels[step_idx]
        if step.aids.hide_cue != lv.heard:
            record(step_idx, None, "aids.hide_cue", str(lv.heard), str(step.aids.hide_cue))
        if seeds:
            sample = rounds.at_level(mode, step_idx, seeds[0])
            if step.aids.read_aloud != sample.read_aloud:
                record(step_idx, seeds[0], "aids.read_aloud", str(sample.read_aloud), str(step.aids.read_aloud))
            if step.aids.say_on_hover != sample.say_on_hover:
                record(step_idx, seeds[0], "aids.say_on_hover", str(sample.say_on_hover), str(step.aids.say_on_hover))
        merged = {**template.generator.params, **step.params}
        params_model: BaseModel = gen.ParamsModel.model_validate(merged)

        for seed in seeds:
            if len(mismatches) >= max_mismatches:
                break
            legacy = rounds.at_level(mode, step_idx, seed)
            try:
                built = gen.generate(vctx, params_model, data_model, template.wording, step, random.Random(seed))
            except Exception as exc:
                record(step_idx, seed, "generate", "ok", f"{type(exc).__name__}: {exc}")
                continue
            if built.prompt != legacy.prompt:
                record(step_idx, seed, "prompt", legacy.prompt, built.prompt)
            if built.say != legacy.say:
                record(step_idx, seed, "say", legacy.say, built.say)
            if list(built.lead) != list(legacy.lead):
                record(step_idx, seed, "lead", repr(list(legacy.lead)), repr(list(built.lead)))
            if built.hear != legacy.hear:
                record(step_idx, seed, "hear", legacy.hear, built.hear)
            _check_stimulus(built, legacy, mode, step_idx, seed, record)
            if scoring == "option_match":
                verdicts += _check_option_match(built, legacy, gen, step_idx, seed, check_reasons, record)
            elif scoring == "arrangement_match":
                verdicts += _check_arrangement_match(built, legacy, gen, step_idx, seed, record)
            elif scoring == "verifier_check":
                verdicts += _check_verifier_match(built, legacy, gen, step_idx, seed, record)

    return ParityReport(
        ok=not mismatches,
        mode=mode.value,
        generator_ref=f"{gen.ref}@{gen.version}",
        steps_checked=steps_to_check,
        seeds_per_step=len(seeds),
        verdicts_checked=verdicts,
        mismatches=mismatches,
    )
