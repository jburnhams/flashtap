"""Track B reusable science classification generator and 9 native templates for zero-round early science skills.

Every picture name is a verified descriptive `strata-etch` asset present in both `catalogue_assets()` and Etch's live
manifest (zero `noto:`/`lucide:` leaks). For `science.biology.plant_parts`, verified concept illustrations are used
today; a future `diagram:plant-parts` Etch `PictureSpec` can drop in as an upgrade once authored in `strata-etch`.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    EmptyModel,
    Step,
    VerificationContext,
    Wording,
)


class ScienceItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    picture: str = Field(min_length=1)
    category: str = Field(min_length=1)
    fact: str = Field(min_length=1)
    trap: str | None = None


class ScienceCategoryPrompt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    category: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    say: str = ""
    near: tuple[str, ...] = Field(
        default=(),
        max_length=12,
        description="Item ids that are close wrong answers to this question, picked before any other (tiles are then "
        "shuffled): a second piece of clothing beside the coat, so the answer is not the only one of its sort.",
    )


class ScienceClassifyData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: tuple[ScienceItem, ...] = Field(min_length=4, max_length=200)
    prompts: tuple[ScienceCategoryPrompt, ...] = Field(min_length=2, max_length=50)

    @model_validator(mode="after")
    def _near_items_exist(self) -> ScienceClassifyData:
        known = {it.id for it in self.items}
        if stray := sorted({i for pr in self.prompts for i in pr.near} - known):
            raise ValueError(f"`near` names items that are not in `items`: {', '.join(stray)}.")
        category = {it.id: it.category for it in self.items}
        if own := sorted(f"{i} in {pr.category}" for pr in self.prompts for i in pr.near if category[i] == pr.category):
            raise ValueError(f"`near` names right answers of its own question: {', '.join(own)}.")
        return self


class ScienceClassifyParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    categories: tuple[str, ...] = ()
    include_traps: bool = True
    mode: Literal["pick"] = "pick"


class ScienceClassifyGenerator:
    """Data-driven science classification generator (`flashtap.science_classify@1`)."""

    ref = "flashtap.science_classify"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ScienceClassifyParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return ScienceClassifyData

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
        return frozenset({"category", "label"})

    def picture_refs(self, params: BaseModel, data: BaseModel) -> list[str]:
        del params
        d = cast("ScienceClassifyData", data)
        return [it.picture for it in d.items]

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del step
        p = cast("ScienceClassifyParams", params)
        d = cast("ScienceClassifyData", data)
        allowed = set(p.categories) if p.categories else {pr.category for pr in d.prompts}
        return sum(1 for it in d.items if it.category in allowed)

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
        p = cast("ScienceClassifyParams", params)
        d = cast("ScienceClassifyData", data)
        allowed = set(p.categories) if p.categories else {pr.category for pr in d.prompts}
        eligible_prompts = [pr for pr in d.prompts if pr.category in allowed]
        chosen_prompt = rng.choice(eligible_prompts)
        targets: list[ScienceItem] = []
        trap_items: list[ScienceItem] = []
        plain_items: list[ScienceItem] = []
        # A step that asks about some categories only draws its wrong answers from them too, while they are enough.
        on_topic = [
            it
            for it in d.items
            if it.category in allowed
            and it.category != chosen_prompt.category
            and (p.include_traps or it.trap is None)  # the skipped traps are no wrong answers
        ]
        items = list(d.items)
        if len(on_topic) >= (step.choices or 3) - 1:
            items = [it for it in items if it.category in allowed]
        if not p.include_traps:  # a step without traps does not ask about one either, while something else can be asked
            items = (
                [it for it in items if it.trap is None or it.category != chosen_prompt.category]
                if any(it.category == chosen_prompt.category and it.trap is None for it in items)
                else items
            )
        for it in items:
            if it.category == chosen_prompt.category:
                targets.append(it)
            elif it.trap is not None:
                if p.include_traps:
                    trap_items.append(it)
            else:
                plain_items.append(it)
        answer = rng.choice(targets)
        n = step.choices or 3
        rng.shuffle(trap_items)
        rng.shuffle(plain_items)
        ordered_wrongs = trap_items + plain_items
        # Guarantee trap items surface regularly across sweeps while keeping distractors varied.
        if trap_items and rng.random() < 0.7:
            wrongs = [trap_items[0], *plain_items[: n - 2]]
            if len(wrongs) < n - 1:
                wrongs.extend(trap_items[1 : n - 1 - len(wrongs) + 1])
        else:
            pool = list(ordered_wrongs)
            rng.shuffle(pool)
            wrongs = pool[: n - 1]
        # The question's own close wrong answers come first, whatever categories the step asks about.
        near = [it for it in d.items if it.id in chosen_prompt.near and (p.include_traps or it.trap is None)]
        if near:
            rng.shuffle(near)
            wrongs = [*near, *(w for w in wrongs if w not in near)][: n - 1]
        opts: list[BuiltOption] = [
            BuiltOption(
                id=answer.id,
                label=answer.label,
                word=answer.label,
                picture=answer.picture,
                correct=True,
                feedback=f"Yes! {answer.fact}",
            )
        ]
        distractors: dict[str, str] = {}
        for w in wrongs:
            reason = w.trap or f"wrong_{chosen_prompt.category}"
            distractors[w.id] = reason
            opts.append(
                BuiltOption(
                    id=w.id,
                    label=w.label,
                    word=w.label,
                    picture=w.picture,
                    correct=False,
                    feedback=f"Not quite. {w.fact}",
                    distractor=reason,
                )
            )
        rng.shuffle(opts)
        return BuiltRound(
            prompt=chosen_prompt.prompt,
            say=chosen_prompt.say or chosen_prompt.prompt,
            options=tuple(opts),
            answer=answer.id,
            stimulus={"kind": "science_cards", "category": chosen_prompt.category},
            key={"option": answer.id, "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        raw = response.get("option_id")
        if raw is None:
            raw = response.get("option")
        chosen = None if raw is None else str(raw)
        if chosen is not None and chosen == key.get("option"):
            return Verdict(True, 1.0)
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)
