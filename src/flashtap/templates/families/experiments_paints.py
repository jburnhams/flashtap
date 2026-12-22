"""Native template generators and builders for Float or Sink (`flashtap.experiment@1`) and Paint Mixing (`flashtap.colour_mix@1`)."""

from __future__ import annotations

import itertools
import random
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Verdict
from strata_python.exercises import floats as material_floats
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    EmptyModel,
    Generator,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
)
from strata_python.templates.model import Text

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import Mode
from flashtap.templates.registry import strip_icon_prefix

_EXPERIMENT_PLACEHOLDERS = frozenset({"name", "answer", "answer_name"})
_COLOUR_MIX_PLACEHOLDERS = frozenset({"first", "first_cap", "second", "colour"})


def _pick_text(text: Text) -> str:
    if isinstance(text, dict):
        return next(iter(text.values()), "")
    return text


def _option_from_response(response: Mapping[str, Any]) -> str | None:
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _pair_id(a: str, b: str) -> str:
    return "+".join(sorted((a, b)))


class ExperimentThing(BaseModel):
    """One object placed over or compared in the float-or-sink tank."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    picture: str
    name: str
    density: float
    level: int


class ExperimentParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: Literal["predict_float", "which_floats"]
    top: int | None = None


class ExperimentData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = "Float or sink"
    fluid_density: float = 1.0
    distractor: str = dx.FLOAT_SINK_SWAPPED
    things: tuple[ExperimentThing, ...]


class ExperimentGenerator:
    """Native generator for `predict_float` and `which_floats` backed by `strata_python.exercises.floats`."""

    ref = "flashtap.experiment"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ExperimentParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return ExperimentData

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return _EXPERIMENT_PLACEHOLDERS

    def picture_refs(self, params: BaseModel, data: BaseModel) -> tuple[str, ...]:
        del params
        d = cast("ExperimentData", data)
        return tuple(strip_icon_prefix(item.picture) for item in d.things)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("ExperimentParams", params)
        if p.variant == "predict_float":
            return 2
        return None

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx
        p = cast("ExperimentParams", params)
        d = cast("ExperimentData", data)
        pool = d.things if p.top is None else tuple(t for t in d.things if t.level <= p.top)
        prompt_tpl = _pick_text(wording.prompt)
        say_tpl = _pick_text(wording.say) or prompt_tpl
        success_tpl = _pick_text(wording.success)
        wrong_tpl = _pick_text(wording.wrong)
        reveal_tpl = _pick_text(wording.reveal)
        if p.variant == "predict_float":
            thing = rng.choice(pool)
            word = "floats" if material_floats(thing.density, d.fluid_density) else "sinks"
            fields = {"name": thing.name, "answer": word, "answer_name": thing.name}
            ask = prompt_tpl.format(**fields)
            say = say_tpl.format(**fields)
            options: list[BuiltOption] = []
            distractors: dict[str, str] = {}
            for choice in ("floats", "sinks"):
                good = choice == word
                why = "" if good else d.distractor
                if why:
                    distractors[choice] = why
                opt_fields = {"name": thing.name, "answer": word, "answer_name": thing.name}
                options.append(
                    BuiltOption(
                        id=choice,
                        label=choice,
                        word=choice,
                        picture=None,
                        correct=good,
                        feedback=(success_tpl if good else wrong_tpl).format(**opt_fields),
                        distractor=why or None,
                        reveal=reveal_tpl.format(**opt_fields) if good else None,
                    )
                )
            pic = strip_icon_prefix(thing.picture)
            # `legacy_stimulus` serializes `ExperimentPicture.thing` directly as `noto:<name>`.
            return BuiltRound(
                prompt=ask,
                say=say,
                pictures=(pic,),
                options=tuple(options),
                answer=word,
                key={"mechanic": "select_one", "option": word, "distractors": distractors},
                stimulus={
                    "mode": Mode.PREDICT_FLOAT.value,
                    "mechanic": "select_one",
                    "experiment": {"title": d.title, "thing": f"noto:{pic}", "label": thing.name},
                },
            )

        choices = step.choices or rounds.MIN_CHOICES
        floating = rng.choice([t for t in pool if material_floats(t.density, d.fluid_density)])
        sinking = rng.sample(
            [t for t in pool if not material_floats(t.density, d.fluid_density)],
            max(1, min(choices, 4) - 1),
        )
        shown = [floating, *sinking]
        rng.shuffle(shown)
        ask_fields = {"name": floating.name, "answer": floating.picture, "answer_name": floating.name}
        ask = prompt_tpl.format(**ask_fields)
        say = say_tpl.format(**ask_fields)
        options = []
        distractors = {}
        for item in shown:
            good = material_floats(item.density, d.fluid_density)
            why = "" if good else d.distractor
            pic = strip_icon_prefix(item.picture)
            if why:
                distractors[pic] = why
            opt_fields = {"name": item.name, "answer": floating.picture, "answer_name": floating.name}
            options.append(
                BuiltOption(
                    id=pic,
                    label=item.name,
                    word=item.name,
                    picture=pic,
                    correct=good,
                    feedback=(success_tpl if good else wrong_tpl).format(**opt_fields),
                    distractor=why or None,
                    reveal=reveal_tpl.format(**opt_fields) if good else None,
                )
            )
        answer_pic = strip_icon_prefix(floating.picture)
        return BuiltRound(
            prompt=ask,
            say=say,
            options=tuple(options),
            answer=answer_pic,
            key={"mechanic": "select_one", "option": answer_pic, "distractors": distractors},
            stimulus={"mode": Mode.WHICH_FLOATS.value, "mechanic": "select_one"},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        chosen = _option_from_response(response)
        if chosen is not None and chosen == key.get("option"):
            return Verdict(True, 1.0)
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


class PaintDef(BaseModel):
    """One paint swatch shown in the colour mixer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    label: str
    css: str


class PaintMixDef(BaseModel):
    """The colour made by combining two paints (stored server-side in `generator.data` only)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    a: str
    b: str
    result: PaintDef


class ColourMixParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: Literal["mix_colours", "mix_makes"]
    top: int | None = None


class ColourMixData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = "Mix two paints"
    paints: tuple[PaintDef, ...]
    mixes: tuple[PaintMixDef, ...]
    sets: dict[str, tuple[str, ...]]
    one_paint_right_distractor: str = dx.ONE_PAINT_RIGHT
    other_mix_distractor: str = dx.OTHER_MIX


class ColourMixGenerator:
    """Native generator for `mix_colours` and `mix_makes` with server-only mix lookup rules in `generator.data`."""

    ref = "flashtap.colour_mix"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ColourMixParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return ColourMixData

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"mix_paints", "select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"verifier_check", "option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return _COLOUR_MIX_PLACEHOLDERS

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx
        p = cast("ColourMixParams", params)
        d = cast("ColourMixData", data)
        paint_map = {paint.id: paint for paint in d.paints}
        results = {(min(m.a, m.b), max(m.a, m.b)): m.result for m in d.mixes}
        set_key = rng.choice(list(d.sets)) if p.top is None else str(p.top)
        if set_key not in d.sets:
            raise ValueError(f"Unknown paint set {p.top!r}.")
        ids = d.sets[set_key]
        pairs = list(itertools.combinations(sorted(ids), 2))
        first, second = rng.choice(pairs)
        made = results[first, second]
        colour = made.label.lower()
        fields = {"first": first, "first_cap": first.capitalize(), "second": second, "colour": colour}
        prompt_tpl = _pick_text(wording.prompt)
        say_tpl = _pick_text(wording.say) or prompt_tpl
        ask = prompt_tpl.format(**fields)
        say = say_tpl.format(**fields)

        if p.variant == "mix_colours":
            answer_id = _pair_id(first, second)
            distractors: dict[str, str] = {}
            for a, b in pairs:
                if (a, b) == (first, second):
                    continue
                why = d.one_paint_right_distractor if {first, second} & {a, b} else d.other_mix_distractor
                distractors[_pair_id(a, b)] = why
            # Never expose `mixer.mixes` (the answer lookup table) in the learner-facing stimulus.
            return BuiltRound(
                prompt=ask,
                say=say,
                answer=answer_id,
                key={
                    "mechanic": "mix_paints",
                    "answer": answer_id,
                    "target_pair": [first, second],
                    "paints": list(ids),
                    "distractors": distractors,
                    "one_paint_right": d.one_paint_right_distractor,
                    "other_mix": d.other_mix_distractor,
                },
                stimulus={
                    "mode": Mode.MIX_COLOURS.value,
                    "mechanic": "mix_paints",
                    "mixer": {
                        "title": d.title,
                        "paints": [paint_map[i].model_dump(mode="json") for i in ids],
                    },
                },
            )

        choices = step.choices or rounds.MIN_CHOICES
        others = [r for pair, r in results.items() if pair[0] in ids and pair[1] in ids and r.id != made.id]
        rng.shuffle(others)
        wrong = [
            (paint_map[rng.choice((first, second))].label, d.one_paint_right_distractor),
            *((r.label, d.other_mix_distractor) for r in others),
        ]
        shown = [(made.label, ""), *wrong[: max(1, min(choices, 4) - 1)]]
        rng.shuffle(shown)
        success_tpl = _pick_text(wording.success)
        wrong_tpl = _pick_text(wording.wrong)
        reveal_tpl = _pick_text(wording.reveal)
        options: list[BuiltOption] = []
        distractors = {}
        for label, why in shown:
            low = label.lower()
            good = not why
            if why:
                distractors[low] = why
            options.append(
                BuiltOption(
                    id=low,
                    label=low,
                    word=low,
                    picture=None,
                    correct=good,
                    feedback=(success_tpl if good else wrong_tpl).format(**fields),
                    distractor=why or None,
                    reveal=reveal_tpl.format(**fields) if good else None,
                )
            )
        return BuiltRound(
            prompt=ask,
            say=say,
            options=tuple(options),
            answer=made.id,
            key={"mechanic": "select_one", "option": made.id, "distractors": distractors},
            stimulus={"mode": Mode.MIX_MAKES.value, "mechanic": "select_one"},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        is_mixer = key.get("mechanic") == "mix_paints"
        if is_mixer:
            raw_pair = response.get("paints")
            if isinstance(raw_pair, list) and len(cast("list[Any]", raw_pair)) == 2:
                first, second = cast("list[Any]", raw_pair)
                opt_id = _pair_id(str(first), str(second))
                if opt_id == key.get("answer"):
                    return Verdict(True, 1.0)
                return Verdict(False, 0.0, reason=distractors.get(opt_id) or str(key.get("other_mix", dx.OTHER_MIX)))
        chosen = _option_from_response(response)
        target = key.get("answer") if is_mixer else key.get("option")
        if chosen is not None and chosen == target:
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        if key.get("mechanic") != "mix_paints":
            answer = str(key.get("option", ""))
            return SampleResponses(valid=({"option_id": answer},), invalid=({"option_id": "__invalid__"},))
        answer = str(key["answer"])
        target_pair = [str(x) for x in cast("list[Any]", key["target_pair"])]
        all_paints = [str(x) for x in cast("list[Any]", key["paints"])]
        others = [p for p in all_paints if p not in target_pair]
        one_right = sorted((target_pair[0], others[0]))
        traps: list[TrapResponse] = [
            TrapResponse(
                response={"paints": one_right},
                misconception=str(key.get("one_paint_right", dx.ONE_PAINT_RIGHT)),
            )
        ]
        if len(others) >= 2:
            traps.append(
                TrapResponse(
                    response={"paints": sorted(others[:2])},
                    misconception=str(key.get("other_mix", dx.OTHER_MIX)),
                )
            )
        return SampleResponses(
            valid=({"paints": target_pair}, {"paints": list(reversed(target_pair))}, {"option_id": answer}),
            invalid=({"paints": one_right}, {"option_id": _pair_id(one_right[0], one_right[1])}),
            traps=tuple(traps),
        )


GENERATORS: tuple[Generator, ...] = (
    ExperimentGenerator(),
    ColourMixGenerator(),
)
