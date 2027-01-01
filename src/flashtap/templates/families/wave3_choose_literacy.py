"""Native template generators and builders for Wave 3 Slice 2 (`choose`, `er_words`, `opposites`, `print_concepts`, `spelling`).

Migrates 20 modes across six cohesive generators:
- `flashtap.choose@1` (`select_one`/`fill_missing`/`brief_exposure`/`audio_respond`, `option_match`): `counting`,
  `find_number`, `missing`, `quick_look`, `listen`, `sounds`, `hear_number`, `which_group`, `quick_dots`, `one_more`,
  `biggest`, `small_letters`.
- `flashtap.er_words@1` (`select_one`, `option_match`): `read_er`, `er_word_for_picture`.
- `flashtap.opposites@1` (`select_one`, `option_match`): `opposite_of`, `opposite_heard`.
- `flashtap.print_concepts@1` (`select_one`, `option_match`): `book_parts`, `robot_book`.
- `flashtap.spelling_build@1` (`sequence`, `arrangement_match`): `spell_word`.
- `flashtap.spelling_choice@1` (`select_one`, `option_match`): `spelled_right`.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator, Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict, check_order
from strata_python.templates import (
    BuiltOption,
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    EmptyModel,
    Generator,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
)

from flashtap import kinds, lexicon, rounds
from flashtap.kinds import Body
from flashtap.mechanics import Mechanic, Mode, unsolved
from flashtap.templates import helpers, own_words
from flashtap.templates.domains import choose, er_words, opposites, print_concepts, spelling
from flashtap.templates.registry import normalize_show, picture_or_none
from flashtap.templates.worded import PLACEHOLDERS, worded

ChooseVariant = Literal[
    "counting",
    "find_number",
    "missing",
    "quick_look",
    "listen",
    "sounds",
    "hear_number",
    "which_group",
    "quick_dots",
    "one_more",
    "biggest",
    "small_letters",
]
ErWordsVariant = Literal["read_er", "er_word_for_picture"]
OppositesVariant = Literal["opposite_of", "opposite_heard"]
PrintConceptsVariant = Literal["book_parts", "robot_book"]

_CHOOSE_BUILDERS: Mapping[ChooseVariant, Callable[[random.Random, int, int | None], Body]] = {
    "counting": choose.counting,
    "find_number": choose.find_number,
    "missing": choose.missing,
    "quick_look": choose.quick_look,
    "listen": choose.listen,
    "sounds": choose.sounds,
    "hear_number": choose.hear_number,
    "which_group": choose.which_group,
    "quick_dots": choose.quick_dots,
    "one_more": choose.one_more,
    "biggest": choose.biggest,
    "small_letters": lambda rng, choices, _top: choose.small_letters(rng, choices),
}
_ER_WORDS_BUILDERS: Mapping[ErWordsVariant, Callable[[random.Random, int, int | None], Body]] = {
    "read_er": lambda rng, choices, _top: er_words.read_er_word(rng, choices),
    "er_word_for_picture": er_words.er_word_for_picture,
}
_OPPOSITES_BUILDERS: Mapping[OppositesVariant, Callable[[random.Random, int], Body]] = {
    "opposite_of": opposites.opposite_of,
    "opposite_heard": opposites.opposite_heard,
}
_PRINT_CONCEPTS_BUILDERS: Mapping[PrintConceptsVariant, Callable[[random.Random, int, int | None], Body]] = {
    "book_parts": print_concepts.book_parts,
    "robot_book": lambda rng, choices, _top: print_concepts.robot_book(rng, choices),
}

_MULTI_PICTURE_OPTION_MODES = frozenset({"which_group"})


def _response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _option_verdict(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    chosen = _response_option(response)
    if chosen is not None and chosen == key.get("option"):
        return Verdict(True, 1.0)
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


def _build_option_round(
    mode_value: str,
    mechanic: str,
    body: Body,
    *,
    exposure_ms: int | None = None,
    peeks: int = 0,
) -> BuiltRound:
    """Convert a `kinds.Body` with `options` into a `BuiltRound` without leaking answers or raw icon prefixes."""
    show_pic = picture_or_none(body.show)
    norm_show = normalize_show(body.show) if body.show else ""
    stimulus: dict[str, Any] = {"mode": mode_value, "mechanic": mechanic}
    if norm_show:
        stimulus["show"] = norm_show
    if body.drawing is not None:
        stimulus["drawing"] = body.drawing.model_dump(mode="json")
    if body.display is not None:
        stimulus["display"] = helpers.strip_display_prefixes(body.display.model_dump(mode="json"))
    if body.run:
        stimulus["run"] = list(body.run)
    option_groups = {o.id: o.group.model_dump(mode="json") for o in body.options if o.group is not None}
    if option_groups:
        stimulus["option_groups"] = option_groups
    captions = {o.id: o.caption for o in body.options if o.caption}
    if captions:
        stimulus["captions"] = captions
    if exposure_ms is not None:
        stimulus["exposure_ms"] = exposure_ms
    if peeks:
        stimulus["peeks"] = peeks
    if mode_value in _MULTI_PICTURE_OPTION_MODES:
        stimulus["option_pictures"] = {o.id: normalize_show(o.picture) for o in body.options}
    else:
        non_asset_pics = {
            o.id: o.picture
            for o in body.options
            if picture_or_none(o.picture) is None and o.picture != o.word and o.picture != o.id
        }
        if non_asset_pics:
            stimulus["option_pictures"] = non_asset_pics
    options = tuple(
        BuiltOption(
            id=o.id,
            label=o.word or picture_or_none(o.picture) or "",
            word=o.word,
            picture=picture_or_none(o.picture),
            correct=o.correct,
            feedback=o.feedback,
            distractor=o.distractor or None,
            reveal=o.reveal or None,
        )
        for o in body.options
    )
    return BuiltRound(
        prompt=body.prompt,
        say=body.say or body.prompt,
        lead=tuple(body.lead),
        hear=body.hear,
        pictures=(show_pic,) if show_pic is not None else (),
        options=options,
        answer=body.answer,
        key={
            "kind": "option",
            "option": body.answer,
            "distractors": {o.id: o.distractor for o in body.options if o.distractor},
        },
        stimulus=stimulus,
    )


def _canonical_placement(key: Mapping[str, Any]) -> dict[str, str]:
    placement: dict[str, str] = {}
    used: set[str] = set()
    for plc in cast("list[dict[str, Any]]", key["places"]):
        holds = int(plc["holds"])
        takes = [str(pid) for pid in cast("list[Any]", plc["takes"])]
        for pid in [t for t in takes if t not in used][:holds]:
            placement[pid] = str(plc["id"])
            used.add(pid)
    return placement


class ChooseParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: ChooseVariant
    top: int | None = None
    exposure_ms: int | None = None
    peeks: int | None = None


class ChooseGenerator:
    """Native generator for the 12 one-tap rounds in `flashtap.kinds.choose`."""

    ref = "flashtap.choose"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ChooseParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset(
            {
                Mechanic.SELECT_ONE.value,
                Mechanic.FILL_MISSING.value,
                Mechanic.BRIEF_EXPOSURE.value,
                Mechanic.AUDIO_RESPOND.value,
            }
        )

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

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
        del ctx, data, wording
        p = cast("ChooseParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = _CHOOSE_BUILDERS[p.variant](rng, choices, p.top)
        if step.aids.hide_cue:
            body = kinds.heard(body)
        exposure_ms, peeks = body.exposure_ms, body.peeks
        if p.exposure_ms is not None:
            exposure_ms, peeks = p.exposure_ms, p.peeks or 0
        elif p.peeks is not None:  # on its own it was dropped: a step may allow more looks at the usual time
            peeks = p.peeks
        mechanic = rounds.TEMPLATES[Mode(p.variant)].mechanic.value
        return _build_option_round(p.variant, mechanic, body, exposure_ms=exposure_ms, peeks=peeks)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("ChooseParams", params)
        if p.variant in ("counting", "quick_look", "quick_dots", "which_group"):
            return p.top if p.top is not None else choose.COUNT_MOST
        if p.variant in ("find_number", "hear_number"):
            return p.top if p.top is not None else choose.NUMBERS[1]
        if p.variant in ("missing", "one_more"):
            return (p.top if p.top is not None else choose.MISSING_RANGE[1]) + 1
        return None


class ErWordsParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: ErWordsVariant
    top: int | None = Field(
        default=None,
        ge=0,
        description="For er_word_for_picture: 0 an er word beside the word inside it (ladder, lad); 1 also one beside a word that opens as it does (father, fat).",
    )


class ErWordsGenerator:
    """Native generator for the 2 `er` word decoding rounds in `flashtap.kinds.er_words`."""

    ref = "flashtap.er_words"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ErWordsParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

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
        del ctx, data, wording
        p = cast("ErWordsParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = _ER_WORDS_BUILDERS[p.variant](rng, choices, p.top)
        return _build_option_round(p.variant, Mechanic.SELECT_ONE.value, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


class OppositesParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: OppositesVariant


class OppositesGenerator:
    """Native generator for the 2 oral opposites rounds in `flashtap.kinds.opposites`."""

    ref = "flashtap.opposites"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return OppositesParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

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
        del ctx, data, wording
        p = cast("OppositesParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = _OPPOSITES_BUILDERS[p.variant](rng, choices)
        return _build_option_round(p.variant, Mechanic.SELECT_ONE.value, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


class PrintConceptsParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: PrintConceptsVariant
    top: int | None = None


class PrintConceptsGenerator:
    """Native generator for the 2 print-concept rounds in `flashtap.kinds.print_concepts`."""

    ref = "flashtap.print_concepts"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return PrintConceptsParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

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
        del ctx, data, wording
        p = cast("PrintConceptsParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = _PRINT_CONCEPTS_BUILDERS[p.variant](rng, choices, p.top)
        return _build_option_round(p.variant, Mechanic.SELECT_ONE.value, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("PrintConceptsParams", params)
        if p.variant == "robot_book":
            return 2
        if p.top == print_concepts.BOOK_WAY:
            # English reading direction is always left-to-right at the BOOK_WAY step.
            return 1
        return 3


class SpellingBuildParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = Field(
        default=None,
        description="How many sounds the word has. 3 and 4 are exact; 5 (the default) or more means five to seven "
        "sounds, so a step set to 5 should be labelled 'five or more sounds'. Ignored with `words`, which are drawn from "
        "whatever their length.",
    )
    single_letters: bool = False  # only words spelt one letter a sound, with no digraph
    spare_tiles: int = Field(default=0, ge=0, le=3)  # letters that stay out, so the grapheme is chosen
    words: tuple[own_words.OwnWord, ...] = ()
    """The words to spell in place of the built-in ones, each with a picture and `parts` unless the app knows it."""

    @model_validator(mode="after")
    def _words_fit(self) -> SpellingBuildParams:
        if self.words:
            own_words.check_words(self.words)
            own_words.things(self.words)
            tiles = [own_words.parts(w) for w in self.words]
            if self.single_letters and any(len(p) > 1 for word in tiles for p in word):
                raise ValueError("words: single_letters is set, but a word has a tile of two letters or more.")
        return self


def _own(p: SpellingBuildParams) -> tuple[tuple[lexicon.Thing, tuple[str, ...]], ...]:
    """A template's own words, each with its tiles."""
    return tuple(zip(own_words.things(p.words), (own_words.parts(w) for w in p.words), strict=True))


class SpellingBuildGenerator:
    """Native generator for `spell_word` (`sequence`, `arrangement_match`) in `flashtap.kinds.spelling`."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.spelling_build"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SpellingBuildParams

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
        p = cast("SpellingBuildParams", params)
        own = _own(p)
        body = spelling.spell_word(rng, 0, p.top, single_letters=p.single_letters, spare_tiles=p.spare_tiles, own=own)
        return worded(self._made(body, step, rng), wording)

    def every(self, params: BaseModel, wording: Wording, step: Step) -> Iterator[BuiltRound]:
        """One round for each word: all this template can say (`native_body.every_native_round`)."""
        p = cast("SpellingBuildParams", params)
        rng = random.Random(0)
        # More spares than there are letters, so every letter that could be a spare tile is laid out and said.
        spare = len(lexicon.words().gpcs) if p.spare_tiles else 0
        words = [{"own": (pair,)} for pair in _own(p)] or [
            {"word": word} for word in spelling.words_to_spell(p.top, p.single_letters)
        ]
        for chosen in words:
            body = spelling.spell_word(
                rng, 0, p.top, single_letters=p.single_letters, spare_tiles=spare, **cast("dict[str, Any]", chosen)
            )
            yield worded(self._made(body, step, rng), wording)

    def _made(self, body: Body, step: Step, rng: random.Random) -> BuiltRound:
        pieces = unsolved(rng, body.pieces, body.places)
        if step.aids.hide_cue:
            body = kinds.heard(body)
        show_pic = picture_or_none(body.show)
        norm_show = normalize_show(body.show) if body.show else ""
        stimulus: dict[str, Any] = {
            "mode": Mode.SPELL_WORD.value,
            "mechanic": Mechanic.SEQUENCE.value,
            "place_pictures": {plc.id: plc.picture for plc in body.places},
        }
        if norm_show:
            stimulus["show"] = norm_show
        expected_order = [plc.takes[0] for plc in body.places]
        built = BuiltRound(
            prompt=body.prompt,
            say=body.say or body.prompt,
            lead=tuple(body.lead),
            hear=body.hear,
            pictures=(show_pic,) if show_pic is not None else (),
            pieces=tuple(
                BuiltPiece(
                    id=pc.id,
                    label=pc.word or picture_or_none(pc.picture) or "",
                    word=pc.word,
                    picture=picture_or_none(pc.picture),
                )
                for pc in pieces
            ),
            places=tuple(
                BuiltPlace(
                    id=plc.id,
                    label=plc.word or picture_or_none(plc.picture) or "",
                    word=plc.word,
                    picture=picture_or_none(plc.picture),
                    takes=tuple(plc.takes),
                    holds=plc.holds,
                )
                for plc in body.places
            ),
            done_feedback=body.done_feedback,
            key={
                "kind": Mechanic.SEQUENCE.value,
                "piece_ids": [pc.id for pc in pieces],
                "places": [{"id": plc.id, "takes": list(plc.takes), "holds": plc.holds} for plc in body.places],
                "expected_order": expected_order,
            },
            stimulus=stimulus,
        )
        return built

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
        if isinstance(response.get("order"), (list, tuple)):
            placed = [str(item) for item in cast("list[Any] | tuple[Any, ...]", response["order"])]
            return check_order(placed, expected)
        raw_placement = response.get("placement")
        if not isinstance(raw_placement, Mapping):
            return Verdict(False, 0.0, reason="missing_placement")
        placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
        places_raw = cast("list[dict[str, Any]]", key["places"])
        place_ids = [str(plc["id"]) for plc in places_raw]
        piece_ids = set(cast("list[str]", key["piece_ids"]))
        if not set(placement) <= piece_ids or not set(placement.values()) <= set(place_ids):
            return Verdict(False, 0.0, reason="unknown_piece_or_place")
        by_place: dict[str, list[str]] = {pid: [] for pid in place_ids}
        for pc_id, plc_id in placement.items():
            by_place[plc_id].append(pc_id)
        if any(len(by_place[pid]) != 1 for pid in place_ids):
            reason = "missing" if len(placement) < len(expected) else "wrong_place"
            return Verdict(False, 0.0, reason=reason)
        return check_order([by_place[pid][0] for pid in place_ids], expected)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
        canonical = _canonical_placement(key)
        return SampleResponses(
            valid=({"placement": canonical}, {"order": expected}),
            invalid=({"placement": {}},),
            traps=(TrapResponse(response={"order": list(reversed(expected))}, misconception="reversed"),),
        )


class SpellingChoiceParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    top: Literal[3, 4, 5] | None = Field(
        default=None, description="How many sounds the word has (5: five or more); empty draws from every word."
    )


class SpellingChoiceGenerator:
    """Native generator for `spelled_right` (`select_one`, `option_match`) in `flashtap.kinds.spelling`."""

    ref = "flashtap.spelling_choice"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SpellingChoiceParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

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
        del ctx, data, wording
        choices = step.choices or rounds.MIN_CHOICES
        body = spelling.spelled_right(rng, choices, cast("SpellingChoiceParams", params).top)
        return _build_option_round(Mode.SPELLED_RIGHT.value, Mechanic.SELECT_ONE.value, body)

    def every(self, params: BaseModel, wording: Wording, step: Step) -> Iterator[BuiltRound]:
        """One round for each word, with all its wrong spellings."""
        del params, wording, step
        for body in spelling.every_spelled_right(random.Random(0)):
            yield _build_option_round(Mode.SPELLED_RIGHT.value, Mechanic.SELECT_ONE.value, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


GENERATORS: tuple[Generator, ...] = (
    ChooseGenerator(),
    ErWordsGenerator(),
    OppositesGenerator(),
    PrintConceptsGenerator(),
    SpellingBuildGenerator(),
    SpellingChoiceGenerator(),
)
