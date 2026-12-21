"""Flashtap's registered `Generator` implementations for `strata_python.templates`.

Two generators bridge the template DB and existing Python logic:
- `flashtap.pool_pick` (v1): native generator for the `specs.POOLS` picture-word round family.
- `flashtap.legacy` (v1): transitional adapter wrapping any `rounds.TEMPLATES[Mode]` builder so all 340 kinds run
  through one template store, verifier, and API pipeline while families migrate incrementally. The five
  state-enumerating mechanics (`set_clock`, `build_chart`, `stamp_grid`, `mix_paints`, `step_pattern`) verify answers
  through structured `Verdict` checks backed by `strata_python.exercises`.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from functools import cache
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Verdict, check_counts, check_symmetry
from strata_python.templates import (
    BuiltOption,
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    EmptyModel,
    GeneratorRegistry,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
)
from strata_python.templates.model import Text

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.learners.store import arranged_right
from flashtap.mechanics import PLACE, Mechanic, Mode, Round
from flashtap.templates import pool_pick

RAW_ICON_PREFIXES = ("noto:", "lucide:")
INTERACTIVE_MECHANICS = frozenset({"set_clock", "build_chart", "stamp_grid", "mix_paints", "step_pattern"})
_BASE_PLACEHOLDERS = frozenset(
    {"word", "picture", "a", "label", "colour", "COLOUR", "letter", "answer_word", "answer_label"}
)
_HEARD_PROMPT = "Listen, then tap the picture."
_ALL_MECHANICS = frozenset(m.value for m in Mechanic)


def strip_icon_prefix(ref: str) -> str:
    """Convert raw `noto:` / `lucide:` asset IDs into descriptive names; preserve `map:` / `diagram:` prefixes."""
    stripped = ref.strip()
    lower = stripped.lower()
    for prefix in RAW_ICON_PREFIXES:
        if lower.startswith(prefix):
            return stripped[len(prefix) :]
    return stripped


def normalize_show(raw: str) -> str:
    """Strip raw `noto:` / `lucide:` prefixes on icon tokens while preserving plain text and map/diagram refs."""
    parts = raw.split()
    if not parts:
        return ""
    if len(parts) == 1:
        return strip_icon_prefix(parts[0])
    return " ".join(strip_icon_prefix(part) if part.lower().startswith(RAW_ICON_PREFIXES) else part for part in parts)


def picture_or_none(ref: str) -> str | None:
    """Return a normalized Etch picture name when `ref` is a single asset ID, else None for text/multi-token strings."""
    if not ref or ":" not in ref:
        return None
    clean = ref.strip()
    if not clean or any(ch.isspace() for ch in clean):
        return None
    lower = clean.lower()
    if lower.startswith(RAW_ICON_PREFIXES):
        return strip_icon_prefix(clean)
    if lower.startswith(("map:", "diagram:", "scene:")):
        return clean
    return None


def _pick_text(text: Text, variant: str) -> str:
    if isinstance(text, dict):
        if variant in text:
            return text[variant]
        return next(iter(text.values()), "")
    return text


def _pick_lead(lead: tuple[str, ...] | dict[str, tuple[str, ...]], variant: str) -> tuple[str, ...]:
    if isinstance(lead, dict):
        if variant in lead:
            return lead[variant]
        return next(iter(lead.values()), ())
    return lead


def _response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _grid_from_id(grid_id: str) -> list[list[bool]]:
    return [[ch == "#" for ch in row] for row in grid_id.split("/") if row]


def _counts_from_id(counts_id: str) -> list[int]:
    return [int(part) for part in counts_id.split(",")]


def _pair_from_id(pair_id: str) -> tuple[str, str]:
    parts = sorted(str(p) for p in pair_id.split("+"))
    if len(parts) != 2:
        return ("", "")
    return (parts[0], parts[1])


class PoolPickParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pool: str
    distractor: str = ""
    names_mode: Literal["told", "inferred", "unnamed"] = "told"
    top: int | None = None
    cue: int | None = None
    show: Text = ""


class PoolPickGenerator:
    """Native generator for picture-word pick rounds backed by `flashtap.templates.pool_pick.POOLS`."""

    ref = "flashtap.pool_pick"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return PoolPickParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one", "audio_respond"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        p = cast("PoolPickParams", params)
        entry = pool_pick.POOLS.get(p.pool)
        if entry is None:
            return _BASE_PLACEHOLDERS
        _, _, extra = entry
        names = set(_BASE_PLACEHOLDERS) | set(extra)
        if p.pool in pool_pick.MATE_POOLS:
            names.add("mate_word")
        return frozenset(names)

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del data
        p = cast("PoolPickParams", params)
        if p.pool not in pool_pick.POOLS:
            raise ValueError(f"Unknown pool {p.pool!r}.")
        raw_why: Any = getattr(dx, p.distractor.upper(), None) if p.distractor else ""
        if p.distractor and not isinstance(raw_why, str):
            raise ValueError(f"Unknown distractor {p.distractor!r}.")
        why: str = raw_why if isinstance(raw_why, str) else ""
        if not p.distractor and p.pool in pool_pick.WITH_DISTRACTOR:
            raise ValueError(f"Pool {p.pool!r} requires a distractor.")
        choices = step.choices or rounds.MIN_CHOICES
        scene = pool_pick.POOLS[p.pool][0](rng, p.top, choices, why)
        answer = scene.answer
        fields: dict[str, str] = {"answer_word": answer.word, "answer_label": answer.label, **scene.fields}
        raw_fields = dict(fields)
        # Normalize picture fields inside placeholders so rendered `show` / `pictures` hold Etch names.
        for key in ("cue_picture", "given_picture"):
            if key in fields:
                fields[key] = strip_icon_prefix(fields[key])
        variant = scene.variant
        success_tpl = _pick_text(wording.success, variant)
        wrong_tpl = _pick_text(wording.wrong, variant) or "No, that's {a}."
        options: list[BuiltOption] = []
        distractor_by_id: dict[str, str] = {}
        for t, w in scene.shown:
            right = t is answer
            extra = {**fields, "mate_word": scene.mates[t.id].word} if t.id in scene.mates else fields
            dist = "" if right else w
            if dist:
                distractor_by_id[t.id] = dist
            options.append(
                BuiltOption(
                    id=t.id,
                    label=t.label,
                    word=t.word,
                    picture=strip_icon_prefix(t.picture),
                    correct=right,
                    feedback=pool_pick.fill(success_tpl, answer, fields)
                    if right
                    else pool_pick.fill(wrong_tpl, t, extra),
                    distractor=dist or None,
                )
            )
        prompt_text = pool_pick.fill(_pick_text(wording.prompt, variant), answer, fields)
        say_tpl = _pick_text(wording.say, variant)
        say_text = pool_pick.fill(say_tpl, answer, fields) if say_tpl else prompt_text
        lead_lines = tuple(pool_pick.fill(line, answer, fields) for line in _pick_lead(wording.lead, variant))
        show_tpl = _pick_text(p.show, variant)
        raw_show = pool_pick.fill(show_tpl, answer, raw_fields) if show_tpl else ""
        rendered_show = normalize_show(raw_show) if raw_show else ""
        if step.aids.hide_cue:
            prompt_text = _HEARD_PROMPT
            raw_show = "noto:speaker-high-volume"
            rendered_show = "speaker-high-volume"
        show_pic = picture_or_none(raw_show)
        if (
            show_pic is None
            and rendered_show
            and not any(ch.isspace() for ch in rendered_show)
            and ctx.etch_assets is not None
            and rendered_show in ctx.etch_assets
        ):
            show_pic = rendered_show
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            lead=lead_lines,
            pictures=(show_pic,) if show_pic is not None else (),
            options=tuple(options),
            answer=answer.id,
            key={
                "option": answer.id,
                "word": answer.word,
                "names_mode": p.names_mode,
                "distractors": distractor_by_id,
            },
            stimulus={"show": rendered_show, "hide_cue": step.aids.hide_cue},
            target_word=answer.word,
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        chosen = _response_option(response)
        if chosen is not None and chosen == key.get("option"):
            return Verdict(True, 1.0)
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        reason = distractors.get(chosen) if chosen is not None else None
        return Verdict(False, 0.0, reason=reason or None)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("PoolPickParams", params)
        if p.pool in ("one_of_a_colour", "all_shapes", "same_colour", "same_shape"):
            return 3
        return None


class LegacyParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: str
    level: int | None = None
    choices: int | None = None


def _build_interactive_key(r: Round) -> dict[str, Any]:
    base: dict[str, Any] = {
        "mechanic": r.mechanic.value,
        "answer": r.answer,
        "distractors": {o.id: o.distractor for o in r.options if o.distractor},
    }
    if r.mechanic is Mechanic.SET_CLOCK and r.clock is not None:
        base["step"] = r.clock.step or 15
        parts = r.answer.removeprefix("t_")
        base["target_hours"] = int(parts[:2])
        base["target_minutes"] = int(parts[2:])
    elif r.mechanic is Mechanic.BUILD_CHART and r.chart is not None:
        base["target_counts"] = _counts_from_id(r.answer)
        base["max"] = r.chart.max
    elif r.mechanic is Mechanic.STAMP_GRID and r.stamps is not None:
        base["target_grid"] = _grid_from_id(r.answer)
        base["mirror"] = r.stamps.mirror
        base["rows"] = r.stamps.rows
        base["columns"] = r.stamps.columns
    elif r.mechanic is Mechanic.MIX_PAINTS and r.mixer is not None:
        base["target_pair"] = list(_pair_from_id(r.answer))
        base["paints"] = [p.id for p in r.mixer.paints]
    elif r.mechanic is Mechanic.STEP_PATTERN and r.sequencer is not None:
        base["target_pattern"] = r.answer
        base["steps"] = r.sequencer.steps
    return base


def _check_interactive(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    mechanic = str(key.get("mechanic", ""))
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    if mechanic == Mechanic.BUILD_CHART.value:
        raw_counts = response.get("counts")
        if isinstance(raw_counts, list):
            got = {str(i): int(x) for i, x in enumerate(cast("list[Any]", raw_counts))}
            target = {str(i): int(x) for i, x in enumerate(cast("list[Any]", key["target_counts"]))}
            return check_counts(got, target)
    elif mechanic == Mechanic.STAMP_GRID.value:
        raw_grid = response.get("grid")
        if isinstance(raw_grid, list):
            got_grid = [[bool(c) for c in cast("list[Any]", row)] for row in cast("list[Any]", raw_grid)]
            target_grid = [[bool(c) for c in row] for row in cast("list[list[bool]]", key["target_grid"])]
            if got_grid == target_grid:
                return Verdict(True, 1.0)
            axis: Literal["vertical", "horizontal"] = (
                "vertical" if str(key.get("mirror", "vertical")) == "vertical" else "horizontal"
            )
            sym = check_symmetry(got_grid, axis)
            return Verdict(False, 0.0, reason=None if sym.correct else (sym.reason or "not_mirrored"))
    elif mechanic == Mechanic.SET_CLOCK.value:
        if "hours" in response and "minutes" in response:
            h, m = int(response["hours"]), int(response["minutes"])
            opt_id = f"t_{h:02d}{m:02d}"
            if opt_id == key["answer"]:
                return Verdict(True, 1.0)
            return Verdict(False, 0.0, reason=distractors.get(opt_id) or "wrong_time")
    elif mechanic == Mechanic.MIX_PAINTS.value:
        raw_pair = response.get("paints")
        if isinstance(raw_pair, list) and len(cast("list[Any]", raw_pair)) == 2:
            opt_id = "+".join(sorted(str(x) for x in cast("list[Any]", raw_pair)))
            if opt_id == key["answer"]:
                return Verdict(True, 1.0)
            return Verdict(False, 0.0, reason=distractors.get(opt_id) or "other_mix")
    elif mechanic == Mechanic.STEP_PATTERN.value:
        raw_pat = response.get("pattern")
        if isinstance(raw_pat, str):
            if raw_pat == key["answer"]:
                return Verdict(True, 1.0)
            return Verdict(False, 0.0, reason=distractors.get(raw_pat) or "wrong_pattern")
    chosen = _response_option(response)
    if chosen is not None and chosen == key.get("answer"):
        return Verdict(True, 1.0)
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


def _interactive_samples(key: Mapping[str, Any]) -> SampleResponses:
    mechanic = str(key.get("mechanic", ""))
    answer = str(key.get("answer", ""))
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    if mechanic == Mechanic.SET_CLOCK.value:
        th, tm = int(key["target_hours"]), int(key["target_minutes"])
        step = int(key["step"])
        wrong_m = (tm + step) % 60
        wrong_h = (th % 12) + 1 if wrong_m == tm else th
        return SampleResponses(
            valid=({"hours": th, "minutes": tm}, {"option_id": answer}),
            invalid=({"hours": wrong_h, "minutes": wrong_m},),
        )
    if mechanic == Mechanic.BUILD_CHART.value:
        target = [int(x) for x in cast("list[Any]", key["target_counts"])]
        off = [target[0] + 1 if target[0] < int(key["max"]) else max(0, target[0] - 1), *target[1:]]
        return SampleResponses(
            valid=({"counts": target}, {"option_id": answer}),
            invalid=({"counts": off},),
        )
    if mechanic == Mechanic.STAMP_GRID.value:
        grid = [[bool(c) for c in row] for row in cast("list[list[bool]]", key["target_grid"])]
        flipped = [list(row) for row in grid]
        flipped[0][0] = not flipped[0][0]
        return SampleResponses(
            valid=({"grid": grid}, {"option_id": answer}),
            invalid=({"grid": flipped},),
        )
    if mechanic == Mechanic.MIX_PAINTS.value:
        target_pair = [str(x) for x in cast("list[Any]", key["target_pair"])]
        all_paints = [str(x) for x in cast("list[Any]", key["paints"])]
        other = next((p for p in all_paints if p not in target_pair), all_paints[0])
        return SampleResponses(
            valid=({"paints": target_pair}, {"option_id": answer}),
            invalid=({"paints": [target_pair[0], other]},),
        )
    if mechanic == Mechanic.STEP_PATTERN.value:
        pat = str(key["target_pattern"])
        flipped_first = ("." if pat[0] == "#" else "#") + pat[1:]
        traps: list[TrapResponse] = []
        if flipped_first in distractors:
            traps.append(TrapResponse(response={"pattern": flipped_first}, misconception=distractors[flipped_first]))
        return SampleResponses(
            valid=({"pattern": pat}, {"option_id": answer}),
            invalid=({"pattern": flipped_first},),
            traps=tuple(traps),
        )
    return SampleResponses(valid=({"option_id": answer},), invalid=({"option_id": "__invalid__"},))


_STIMULUS_FIELDS = (
    "clock",
    "until",
    "fraction",
    "drawing",
    "map",
    "ring",
    "chart",
    "grid",
    "stamps",
    "experiment",
    "beat",
    "ladder",
    "sequencer",
)


def legacy_stimulus(mode: Mode, r: Round) -> dict[str, Any]:
    """Copy learner-facing stimulus fields from a legacy `Round` without exposing answer keys (`mixer.mixes`)."""
    stim: dict[str, Any] = {"mode": mode.value, "mechanic": r.mechanic.value}
    if r.show:
        stim["show"] = normalize_show(r.show)
    if r.run:
        stim["run"] = list(r.run)
    if r.exposure_ms is not None:
        stim["exposure_ms"] = r.exposure_ms
    if r.peeks:
        stim["peeks"] = r.peeks
    for name in _STIMULUS_FIELDS:
        val: Any = getattr(r, name)
        if val is not None:
            stim[name] = val.model_dump(mode="json")
    if r.mixer is not None:
        stim["mixer"] = {
            "title": r.mixer.title,
            "paints": [paint.model_dump(mode="json") for paint in r.mixer.paints],
        }
    return stim


class LegacyGenerator:
    """Transitional generator wrapping existing `flashtap.rounds` builders."""

    ref = "flashtap.legacy"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return LegacyParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return _ALL_MECHANICS

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match", "arrangement_match", "verifier_check"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, wording
        p = cast("LegacyParams", params)
        mode = Mode(p.mode)
        seed = rng.randrange(rounds.SEED_LIMIT)
        if p.level is not None:
            r = rounds.at_level(mode, p.level, seed)
        else:
            r = rounds.generate(mode, p.choices or step.choices or rounds.MIN_CHOICES, seed)
        show_pic = picture_or_none(r.show)
        is_interactive = r.mechanic.value in INTERACTIVE_MECHANICS
        if r.mechanic in PLACE:
            key: dict[str, Any] = {
                "kind": "placement",
                "places": [{"id": plc.id, "takes": list(plc.takes), "holds": plc.holds} for plc in r.places],
                "piece_ids": [pc.id for pc in r.pieces],
            }
            return BuiltRound(
                prompt=r.prompt,
                say=r.say,
                lead=tuple(r.lead),
                hear=r.hear,
                pictures=(show_pic,) if show_pic is not None else (),
                pieces=tuple(
                    BuiltPiece(id=pc.id, label=pc.word or pc.picture, word=pc.word, picture=picture_or_none(pc.picture))
                    for pc in r.pieces
                ),
                places=tuple(
                    BuiltPlace(
                        id=plc.id,
                        label=plc.word or plc.picture,
                        word=plc.word,
                        picture=picture_or_none(plc.picture),
                        takes=tuple(plc.takes),
                        holds=plc.holds,
                    )
                    for plc in r.places
                ),
                done_feedback=r.done_feedback,
                key=key,
                stimulus={"mode": mode.value, "mechanic": r.mechanic.value, "round": r.model_dump(mode="json")},
            )
        if is_interactive:
            return BuiltRound(
                prompt=r.prompt,
                say=r.say,
                lead=tuple(r.lead),
                hear=r.hear,
                pictures=(show_pic,) if show_pic is not None else (),
                answer=r.answer,
                key=_build_interactive_key(r),
                stimulus=legacy_stimulus(mode, r),
            )
        options = tuple(
            BuiltOption(
                id=o.id,
                label=o.word or o.picture,
                word=o.word,
                picture=picture_or_none(o.picture),
                correct=o.correct,
                feedback=o.feedback,
                distractor=o.distractor or None,
                reveal=o.reveal or None,
            )
            for o in r.options
        )
        return BuiltRound(
            prompt=r.prompt,
            say=r.say,
            lead=tuple(r.lead),
            hear=r.hear,
            pictures=(show_pic,) if show_pic is not None else (),
            options=options,
            answer=r.answer,
            key={
                "kind": "option",
                "option": r.answer,
                "distractors": {o.id: o.distractor for o in r.options if o.distractor},
            },
            stimulus=legacy_stimulus(mode, r),
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if "mechanic" in key and str(key["mechanic"]) in INTERACTIVE_MECHANICS:
            return _check_interactive(key, response)
        if key.get("kind") == "placement":
            raw_placement = response.get("placement")
            if not isinstance(raw_placement, dict):
                return Verdict(False, 0.0, reason="missing_placement")
            placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
            places_raw = cast("list[dict[str, Any]]", key.get("places", []))
            piece_ids = set(cast("list[str]", key.get("piece_ids", [])))
            if not set(placement) <= piece_ids or not set(placement.values()) <= {str(p["id"]) for p in places_raw}:
                return Verdict(False, 0.0, reason="unknown_piece_or_place")
            dummy = Round.model_validate(
                {
                    "mode": Mode.GIVE,
                    "version": 1,
                    "content": {},
                    "choices": 2,
                    "seed": 0,
                    "mechanic": Mechanic.GIVE_N,
                    "skills": [],
                    "prompt": "",
                    "say": "",
                    "pieces": [{"id": pid, "picture": pid, "word": pid} for pid in sorted(piece_ids)],
                    "places": [
                        {
                            "id": str(p["id"]),
                            "picture": str(p["id"]),
                            "word": str(p["id"]),
                            "takes": list(cast("list[str]", p["takes"])),
                            "holds": int(p["holds"]),
                        }
                        for p in places_raw
                    ],
                }
            )
            return Verdict(True, 1.0) if arranged_right(dummy, placement) else Verdict(False, 0.0, reason="wrong_place")
        chosen = _response_option(response)
        if chosen is not None and chosen == key.get("option"):
            return Verdict(True, 1.0)
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        if "mechanic" in key and str(key["mechanic"]) in INTERACTIVE_MECHANICS:
            return _interactive_samples(key)
        if key.get("kind") == "placement":
            placement: dict[str, str] = {}
            used: set[str] = set()
            for plc in built.places:
                limit = plc.holds if plc.holds is not None else len(plc.takes)
                chosen = [pid for pid in plc.takes if pid not in used][:limit]
                for pid in chosen:
                    placement[pid] = plc.id
                    used.add(pid)
            return SampleResponses(
                valid=({"placement": placement},),
                invalid=({"placement": {}},),
            )
        answer = str(key.get("option", ""))
        return SampleResponses(valid=({"option_id": answer},), invalid=({"option_id": "__invalid__"},))


@cache
def default_registry() -> GeneratorRegistry:
    """Flashtap's default generator registry (`flashtap.pool_pick@1`, Track A Wave 1-3, Track B natives, `strata.maths.*@1`, `flashtap.legacy@1`)."""
    from flashtap.templates.families import ALL_GENERATORS
    from flashtap.templates.track_b import TRACK_B_GENERATORS
    from flashtap.templates.track_b_mep import register_mep_generators

    reg = GeneratorRegistry()
    reg.register(PoolPickGenerator())
    for gen in ALL_GENERATORS:
        reg.register(gen)
    register_mep_generators(reg)
    reg.register(LegacyGenerator())
    for gen in TRACK_B_GENERATORS:
        reg.register(gen)
    return reg
