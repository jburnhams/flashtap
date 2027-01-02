"""Flashtap's registered `Generator` implementations for `strata_python.templates`.

Registers `flashtap.pool_pick` (v1), all Track A Wave 1-3 native generators, overlay generators
(`flashtap.story_overlay@1`, `flashtap.lesson_overlay@1`), Track B natives, and `strata.maths.*@1`. Zero legacy
wrappers remain.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from functools import cache
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    EmptyModel,
    GeneratorRegistry,
    Step,
    VerificationContext,
    Wording,
)
from strata_python.templates.model import Text

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import Mode, Round
from flashtap.templates import pool_pick
from flashtap.templates.quiet import READ_TILES

RAW_ICON_PREFIXES = ("noto:", "lucide:")
INTERACTIVE_MECHANICS = frozenset({"set_clock", "build_chart", "stamp_grid", "mix_paints", "step_pattern"})
_BASE_PLACEHOLDERS = frozenset(
    {"word", "picture", "a", "label", "colour", "COLOUR", "letter", "answer_word", "answer_label"}
)
_HEARD_PROMPT = "Listen, then tap the picture."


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
    if lower.startswith("picture:"):  # one the template asked for by name (`wanted`)
        return clean.split(":", 1)[1]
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


def response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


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
            raise ValueError(f"Unknown pool {p.pool!r}. Pools: {', '.join(sorted(pool_pick.POOLS))}.")
        raw_why: Any = getattr(dx, p.distractor.upper(), None) if p.distractor else ""
        if p.distractor and not isinstance(raw_why, str):
            known = sorted(n.lower() for n, v in vars(dx).items() if n.isupper() and isinstance(v, str))
            raise ValueError(f"Unknown distractor {p.distractor!r}. Distractors: {', '.join(known)}.")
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
            stimulus={"show": rendered_show, "hide_cue": step.aids.hide_cue}
            | ({READ_TILES: True} if scene.read else {}),
            target_word=answer.word,
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        chosen = response_option(response)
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


_STIMULUS_FIELDS = (
    "clock",
    "until",
    "fraction",
    "drawing",
    "map",
    "ring",
    "builder",
    "chart",
    "grid",
    "stamps",
    "experiment",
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


@cache
def default_registry() -> GeneratorRegistry:
    """Flashtap's default generator registry (100% native: zero `flashtap.legacy@1`)."""
    from flashtap.templates.array_count import ArrayCountGenerator
    from flashtap.templates.authored_build import AuthoredBuildGenerator
    from flashtap.templates.authored_choice import AuthoredChoiceGenerator
    from flashtap.templates.authored_sort import AuthoredSortGenerator
    from flashtap.templates.circuit import CircuitGenerator
    from flashtap.templates.daylight import DaylightGenerator
    from flashtap.templates.families import ALL_GENERATORS
    from flashtap.templates.food_web import FoodWebGenerator
    from flashtap.templates.globe import GlobeGenerator
    from flashtap.templates.own_wording import OwnWording
    from flashtap.templates.particle_state import ParticleStateGenerator
    from flashtap.templates.robot_plan import RobotPlanGenerator
    from flashtap.templates.sentence_build import SentenceBuildGenerator
    from flashtap.templates.sorting_key import SortingKeyGenerator
    from flashtap.templates.tempo import TempoCompareGenerator
    from flashtap.templates.track_b import TRACK_B_GENERATORS
    from flashtap.templates.track_b_mep import register_mep_generators

    reg = GeneratorRegistry()
    reg.register(RobotPlanGenerator())
    reg.register(PoolPickGenerator())  # words its own lines from the template already
    reg.register(AuthoredBuildGenerator())
    reg.register(AuthoredSortGenerator())
    reg.register(AuthoredChoiceGenerator())
    reg.register(OwnWording(ArrayCountGenerator()))
    reg.register(SentenceBuildGenerator())
    reg.register(OwnWording(DaylightGenerator()))
    reg.register(OwnWording(GlobeGenerator()))
    reg.register(OwnWording(TempoCompareGenerator()))
    reg.register(OwnWording(CircuitGenerator()))
    reg.register(OwnWording(SortingKeyGenerator()))
    reg.register(OwnWording(FoodWebGenerator()))
    reg.register(OwnWording(ParticleStateGenerator()))
    for gen in (*ALL_GENERATORS, *TRACK_B_GENERATORS):
        reg.register(OwnWording(gen))
    register_mep_generators(reg)  # strata-python's generators read `wording` themselves
    return reg
