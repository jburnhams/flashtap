"""`flashtap.authored_build`: the learner puts a template's own word together, part by part.

`authored_choice` only asks a learner to spot an answer. A spelling or word-building skill needs the answer made, and
`spelling_build` draws its words from the packs, so a skill with its own words (-ch or -tch, plurals, homophones) has
no other way to ask for it.
"""

from __future__ import annotations

import random
import re
from collections.abc import Mapping
from typing import Any, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict, check_order
from strata_python.templates import (
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    EmptyModel,
    PooledParams,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
    drawn,
)

from flashtap.mechanics import Mechanic, Mode
from flashtap.templates.registry import normalize_show, picture_or_none
from flashtap.templates.worded import PLACEHOLDERS, worded

_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")


class AuthoredBuildParams(PooledParams):
    """A word to build from its tiles. Without `say` the round is a dictation: the word is said, on every step and
    whatever the aids, because it is the question."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    answer: str = Field(min_length=2, max_length=40, description="What is built, such as `catch` or `boxes`.")
    parts: tuple[str, ...] = Field(
        default=(),
        max_length=len(_ORDINALS),
        description="`answer` cut into the tiles, such as `['c','a','tch']`; one letter each when empty.",
    )
    spare: tuple[str, ...] = Field(
        default=(),
        max_length=3,
        description="Tiles that stay out, such as the wrong spelling `ch`; a step's `choices` does not cut them.",
    )
    say: str = Field(default="", max_length=300, description="Spoken first; `Spell <answer>.` and how to, when empty.")
    question: str = Field(default="", max_length=200, description="The line printed; never name the answer.")
    picture: str = Field(default="", description="A picture above, such as `noto:cat` or `picture:kite`.")
    why: str = Field(default="", max_length=200, description="Said after the word is built.")
    hint: str = Field(
        default="",
        max_length=200,
        description="Said after a wrong arrangement: the rule or clue to check, without spelling the answer.",
    )

    @property
    def tiles(self) -> tuple[str, ...]:
        return self.parts or tuple(self.answer)

    @model_validator(mode="after")
    def _builds_the_answer(self) -> Self:
        if "" in self.spare or set(self.spare) & set(self.tiles):
            raise ValueError("`spare` tiles stay out: none empty, and none the same as a tile the word needs.")
        if "".join(self.tiles) != self.answer or not 2 <= len(self.tiles) <= len(_ORDINALS) or "" in self.tiles:
            raise ValueError(f"`parts` must join to `answer`, in 2 to {len(_ORDINALS)} tiles.")
        if any(
            re.search(rf"(?<!\w){re.escape(self.answer)}(?!\w)", line, re.IGNORECASE)
            for line in (self.question, self.hint)
        ):
            raise ValueError("Neither `question` nor `hint` may name the answer.")
        if self.picture and picture_or_none(self.picture) is None:
            raise ValueError("`picture` is one name with its set, such as `noto:cat` or `picture:kite`.")
        return self


class AuthoredBuildGenerator:
    ref = "flashtap.authored_build"
    version = 1
    words_itself = True

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return AuthoredBuildParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SEQUENCE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"arrangement_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return PLACEHOLDERS

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = drawn(cast("AuthoredBuildParams", params), rng)
        parts = p.tiles
        texts = {f"t{i}": t for i, t in enumerate(parts)} | {f"x{i}": t for i, t in enumerate(p.spare)}
        pile = list(texts)
        rng.shuffle(pile)
        # A pile that already reads as the answer asks only to be copied. Not with two tiles: refusing that order leaves
        # only the reversed one, so a stem would sit in the same place every time (always last after a prefix).
        while len(parts) > 2 and len(set(parts)) > 1 and [texts[k] for k in pile if k.startswith("t")] == list(parts):
            rng.shuffle(pile)
        places = tuple(
            # Either of two like tiles (the l and l of `ball`) fills either of their places.
            BuiltPlace(
                id=_ORDINALS[i],
                label=_ORDINALS[i],
                word=_ORDINALS[i],
                takes=tuple(k for k, v in texts.items() if v == part),
                holds=1,
            )
            for i, part in enumerate(parts)
        )
        picture = "" if step.aids.hide_cue else p.picture
        shown = picture_or_none(picture)
        prompt = p.question or "Put the tiles in order to spell the word."
        done = f"Yes! That spells {p.answer}: {'-'.join(p.answer)}." + (f" {p.why}" if p.why else "")
        stimulus: dict[str, Any] = {
            "mode": Mode.SPELL_WORD.value,
            "mechanic": Mechanic.SEQUENCE.value,
            "place_pictures": {plc.id: "" for plc in places},
        }
        if p.hint:
            stimulus["miss"] = p.hint
        if picture:
            stimulus["show"] = normalize_show(picture)
        built = BuiltRound(
            prompt=prompt,
            say=p.say or f"Spell {p.answer}. Tap its {'letters' if max(map(len, parts)) == 1 else 'parts'} in order.",
            pictures=(shown,) if shown else (),
            pieces=tuple(BuiltPiece(id=k, label=texts[k], word=texts[k]) for k in pile),
            places=places,
            done_feedback=done,
            key={
                "kind": Mechanic.SEQUENCE.value,
                "texts": texts,
                "parts": list(parts),
                "places": [{"id": plc.id, "takes": list(plc.takes), "holds": 1} for plc in places],
                "expected_order": [f"t{i}" for i in range(len(parts))],
            },
            stimulus=stimulus,
        )
        # One template line for every word would hide what each asks, unless it carries the round's own.
        if "{prompt}" not in str(wording.prompt):
            wording = wording.model_copy(update={"prompt": "", "say": ""})
        success = str(wording.success) if "{answer}" in str(wording.success) else ""
        # A kept success line replaces the whole finished line, so the word's own reason goes after it. A built word
        # has no right tile for `worded` to read `{answer}` from, so it is filled here.
        success = success.replace("{answer}", p.answer)
        wording = wording.model_copy(update={"success": f"{success} {p.why}" if success and p.why else success})
        return worded(built, wording)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        texts = cast("dict[str, str]", key["texts"])
        parts = cast("list[str]", key["parts"])
        order = response.get("order")
        if isinstance(order, (list, tuple)):
            placed = [texts.get(str(k), "") for k in cast("list[Any]", order)]
            return check_order(placed, parts)
        placement = response.get("placement")
        if not isinstance(placement, Mapping):
            return Verdict(False, 0.0, reason="missing_placement")
        at = {str(plc): texts.get(str(pc), "") for pc, plc in cast("Mapping[Any, Any]", placement).items()}
        return check_order([at.get(_ORDINALS[i], "") for i in range(len(parts))], parts)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        expected = [str(k) for k in cast("list[Any]", key["expected_order"])]
        return SampleResponses(
            valid=({"placement": {k: _ORDINALS[i] for i, k in enumerate(expected)}}, {"order": expected}),
            invalid=({"placement": {}},),
            # A word whose parts read the same backwards ("t", "igh", "t") has no reversed mistake to make.
            traps=()
            if [str(p) for p in cast("list[Any]", key["parts"])][::-1] == list(key["parts"])
            else (TrapResponse(response={"order": list(reversed(expected))}, misconception="reversed"),),
        )

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return None
