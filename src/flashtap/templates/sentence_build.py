"""`flashtap.sentence_build`: the learner hears a sentence and builds it from word tiles (strata-react's
`SentenceBuilder`), with the capital letter and the full stop as tiles of their own.

It is a `sequence` round like `authored_build`: the slots are places `slot-0`, `slot-1`, … in the order the board
draws them, and every tile has one. There are no spare words, since the board has a slot for each tile.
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

from flashtap.mechanics import Mechanic, Mode, SentenceTiles
from flashtap.templates.registry import normalize_show, picture_or_none
from flashtap.templates.worded import PLACEHOLDERS, worded

# The keys strata-react's `SentenceBuilder` gives its two extra tiles.
CAPITAL = "capital"
STOP = "stop"


class SentenceBuildParams(PooledParams):
    """A sentence to hear and build. Its words are the tiles, as written: give the first one in lower case when
    `capital` is on."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    words: tuple[str, ...] = Field(min_length=2, max_length=8, description="Such as `['the','dog','ran']`.")
    capital: bool = Field(default=True, description="A capital letter tile goes first.")
    stop: bool = Field(default=True, description="A full stop tile goes last.")
    picture: str = Field(default="", description="A picture above, such as `noto:dog`.")
    hint: str = Field(default="", max_length=200, description="Said after a wrong order, without giving the sentence.")

    @property
    def sentence(self) -> str:
        said = " ".join(self.words)
        if self.capital:
            said = said[0].upper() + said[1:]
        return said + ("." if self.stop else "")

    @model_validator(mode="after")
    def _is_a_sentence(self) -> Self:
        if any(not w or re.search(r"\s", w) or w.endswith(".") for w in self.words):
            raise ValueError("Each of `words` is one word, with no spaces and no full stop.")
        if len(set(self.words)) < 2:
            raise ValueError("`words` needs two different words, or there is no order to find.")
        if self.picture and picture_or_none(self.picture) is None:
            raise ValueError("`picture` is one name with its set, such as `noto:dog`.")
        return self


class SentenceBuildGenerator:
    ref = "flashtap.sentence_build"
    version = 1
    words_itself = True

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SentenceBuildParams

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
        p = drawn(cast("SentenceBuildParams", params), rng)
        ids = [f"t{i}" for i in range(len(p.words))]
        texts = dict(zip(ids, p.words, strict=True))
        expected = ([CAPITAL] if p.capital else []) + ids + ([STOP] if p.stop else [])
        texts |= ({CAPITAL: "Aa"} if p.capital else {}) | ({STOP: "."} if p.stop else {})
        pile = list(ids)
        rng.shuffle(pile)
        # A pile that already reads as the sentence asks only to be copied.
        while [texts[k] for k in pile] == list(p.words):
            rng.shuffle(pile)
        pile += [k for k in (CAPITAL, STOP) if k in texts]
        places = tuple(
            BuiltPlace(
                id=f"slot-{i}",
                label=f"word {i + 1}",
                word=f"word {i + 1}",
                # Either of two like words fills either of their slots.
                takes=tuple(k for k, v in texts.items() if v == texts[key]),
                holds=1,
            )
            for i, key in enumerate(expected)
        )
        shown = None if step.aids.hide_cue else picture_or_none(p.picture)
        stimulus: dict[str, Any] = {
            "mode": Mode.SPELL_WORD.value,
            "mechanic": Mechanic.SEQUENCE.value,
            "builder": SentenceTiles(capital=p.capital, stop=p.stop).model_dump(mode="json"),
        }
        if p.hint:
            stimulus["miss"] = p.hint
        if shown:
            stimulus["show"] = normalize_show(p.picture)
        built = BuiltRound(
            prompt="Build the sentence you hear.",
            say=f"Build this sentence. {p.sentence}",
            pictures=(shown,) if shown else (),
            pieces=tuple(BuiltPiece(id=k, label=texts[k], word=texts[k]) for k in pile),
            places=places,
            done_feedback=f"Yes! {p.sentence}",
            key={
                "kind": Mechanic.SEQUENCE.value,
                "texts": texts,
                "parts": [texts[k] for k in expected],
                "places": [{"id": plc.id, "takes": list(plc.takes), "holds": 1} for plc in places],
                "expected_order": expected,
            },
            stimulus=stimulus,
        )
        # One template line for every sentence would hide which is asked, unless it carries the round's own.
        if "{prompt}" not in str(wording.prompt):
            wording = wording.model_copy(update={"prompt": "", "say": ""})
        return worded(built, wording.model_copy(update={"success": ""}))

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        texts = cast("dict[str, str]", key["texts"])
        parts = cast("list[str]", key["parts"])
        order = response.get("order")
        if isinstance(order, (list, tuple)):
            return check_order([texts.get(str(k), "") for k in cast("list[Any]", order)], parts)
        placement = response.get("placement")
        if not isinstance(placement, Mapping):
            return Verdict(False, 0.0, reason="missing_placement")
        at = {str(plc): texts.get(str(pc), "") for pc, plc in cast("Mapping[Any, Any]", placement).items()}
        return check_order([at.get(f"slot-{i}", "") for i in range(len(parts))], parts)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        expected = [str(k) for k in cast("list[Any]", key["expected_order"])]
        return SampleResponses(
            valid=({"placement": {k: f"slot-{i}" for i, k in enumerate(expected)}}, {"order": expected}),
            invalid=({"placement": {}},),
            traps=(TrapResponse(response={"order": list(reversed(expected))}, misconception="reversed"),),
        )

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return None
