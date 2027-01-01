"""The params by which a template fixes a generator's rounds without a change of code (`docs/template-controls.md`).

`use_wording`: most generators ignored `wording` without saying so (37 of them, 2026-12-25), and stored templates hold
lines that have never been shown, some with placeholders nothing fills, so it is asked for, not switched on. The others
(`wrong_for`, `not_words`, `not_mistakes`, `pictures`) are what authoring agents reported they could not do
(2026-12-30). Each is empty by default and leaves a seed's round as it was.
"""

from __future__ import annotations

import random
import re
from collections.abc import Collection, Iterator, Mapping
from dataclasses import replace
from string import Formatter
from typing import Any, cast

from pydantic import BaseModel, Field, create_model, field_validator
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltPiece, BuiltRound, Generator, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap import pictured
from flashtap.templates.own_words import check_picture
from flashtap.templates.registry import picture_or_none
from flashtap.templates.worded import PLACEHOLDERS, fill, worded

FIELD = "use_wording"
# `distractors`' names, and the few a generator writes where it makes the option.
MISTAKES = frozenset(v for k, v in vars(dx).items() if k.isupper() and isinstance(v, str)) | {
    "double_counted",
    "skipped_item",
    "wrong_grapheme",
    "wrong_sentence_match",
    "other_place",
    "dropped_cluster_letter",
    "wrong_cluster",
    "misc.english.mirror_letters",
    "misc.english.letter_name_for_sound",
    "misc.english.added_schwa",
}
_DRAWS = 40  # redraws before giving up: a word or mistake in 9 of 10 rounds still gets through 98 times in 100


def _known(tags: Collection[str]) -> None:
    if unknown := sorted(set(tags) - MISTAKES):
        raise ValueError(f"Unknown mistake {', '.join(unknown)}. Mistakes: {', '.join(sorted(MISTAKES))}.")


class _Controls(BaseModel):
    use_wording: bool = Field(
        default=False,
        description=(
            "Show the template's `wording` in place of the generator's own lines; a field left empty keeps the line. "
            "Placeholders: {answer} and {tapped} (the right tile's word and the tapped one's), {prompt} and {say} (the "
            "generator's), {explain} (its line for that tile). For a question, tiles or pieces no generator draws, use "
            "flashtap.authored_choice, authored_sort or authored_build."
        ),
    )
    wrong_for: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "A wrong-tap line for each kind of mistake, {mistake: line}, over `wording.wrong` and with the same "
            "placeholders; needs no use_wording. Mistakes (a sampled wrong option's `distractor` says which it is): "
            + ", ".join(sorted(MISTAKES))
        ),
    )
    not_words: list[str] = Field(
        default_factory=list,
        description="Draw no round that shows or says any of these words (whole words, any case).",
    )
    not_mistakes: list[str] = Field(
        default_factory=list,
        description=(
            "Draw no wrong option of these kinds (the names `wrong_for` lists). The number of tiles stays; where the "
            "generator has no other wrong option to offer, the round fails to build."
        ),
    )
    pictures: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Draw a word's tile or piece with another picture, {word: ref}, e.g. {'chicken': 'noto:chicken'}. A tile "
            "drawn as a clock, shape or other drawing is not a picture and keeps it."
        ),
    )

    @field_validator("not_words")
    @classmethod
    def _words(cls, words: list[str]) -> list[str]:
        if not all(w.strip() for w in words):  # a blank word is "in" every line, so no round would ever build
            raise ValueError("not_words must not have an empty word.")
        return words

    @field_validator("wrong_for")
    @classmethod
    def _lines(cls, lines: dict[str, str]) -> dict[str, str]:
        _known(lines)
        for tag, line in lines.items():
            names = {name for _, name, _, _ in Formatter().parse(line) if name is not None}
            if not line.strip() or names - PLACEHOLDERS:
                allowed = ", ".join(f"{{{p}}}" for p in sorted(PLACEHOLDERS))
                raise ValueError(f"The line for {tag!r} must not be empty and may name only {allowed}.")
        return lines

    @field_validator("not_mistakes")
    @classmethod
    def _tags(cls, tags: list[str]) -> list[str]:
        _known(tags)
        return tags

    @field_validator("pictures")
    @classmethod
    def _refs(cls, pictures: dict[str, str]) -> dict[str, str]:
        for ref in pictures.values():
            check_picture(ref)
        return pictures


CONTROLS = frozenset(_Controls.model_fields)


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in cast("Mapping[object, object]", value).values():
            yield from _strings(item)
    elif isinstance(value, list | tuple):
        for item in cast("Collection[object]", value):
            yield from _strings(item)


def _shows(built: BuiltRound, words: Collection[str]) -> bool:
    said = [built.prompt, built.say, built.hear, *built.lead, built.target_word or "", *_strings(built.stimulus)]
    said += [text for o in (*built.options, *built.pieces, *built.places) for text in (o.word or "", o.label)]
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.IGNORECASE) for w in words for text in said)


def as_filtered(built: BuiltRound, params: BaseModel) -> BuiltRound | None:
    """A declared round (`native_body.every_native_round`, every wrong answer at once) without what `not_words` and
    `not_mistakes` keep a drawn round from having; None where no drawn round could be this one."""
    words: list[str] = getattr(params, "not_words", None) or []
    banned: list[str] = getattr(params, "not_mistakes", None) or []
    if not words and not banned:
        return built
    bare = replace(built, options=(), pieces=(), stimulus={})
    options = tuple(
        o
        for o in built.options
        if o.correct or not (o.distractor in banned or _shows(replace(bare, options=(o,)), words))
    )
    needed = {piece for place in built.places for piece in place.takes}
    pieces = tuple(p for p in built.pieces if p.id in needed or not _shows(replace(bare, pieces=(p,)), words))
    if len(options) < 2 <= len(built.options):  # no wrong answer left to choose from, so never a round
        return None
    kept = replace(built, options=options, pieces=pieces)
    return None if words and _shows(kept, words) else kept


def _repictured(built: BuiltRound, pictures: Mapping[str, str]) -> BuiltRound:
    refs = {word.casefold(): picture_or_none(ref) for word, ref in pictures.items()}
    moved: dict[str, str] = {}  # old picture -> new, for the same picture shown above the tiles

    def drawn[T: (BuiltOption, BuiltPiece)](tile: T) -> T:
        ref = refs.get((tile.word or "").casefold()) or refs.get(tile.label.casefold())
        if ref is None:
            return tile
        if tile.picture:
            moved[tile.picture] = ref
        return replace(tile, picture=ref)

    options = tuple(drawn(o) for o in built.options)
    pieces = tuple(drawn(p) for p in built.pieces)
    target = refs.get((built.target_word or "").casefold())
    shown = tuple(moved.get(p, p) for p in built.pictures)
    if target and len(shown) == 1:  # a round whose tiles are words shows the target's picture alone
        moved[built.pictures[0]] = target
        shown = (target,)
    stimulus = dict(built.stimulus)
    if (show := stimulus.get("show")) in moved:
        stimulus["show"] = moved[str(show)]
    return replace(built, options=options, pieces=pieces, pictures=shown, stimulus=stimulus)


def _explained(built: BuiltRound, lines: Mapping[str, str]) -> BuiltRound:
    right = next((o.word or o.label for o in built.options if o.correct), "")

    def option(o: BuiltOption) -> BuiltOption:
        line = "" if o.correct else lines.get(o.distractor or "", "")
        if not line:
            return o
        values = {"answer": right, "tapped": o.word or o.label, "prompt": built.prompt, "say": built.say}
        return replace(o, feedback=fill(line, values | {"explain": o.feedback}))

    return replace(built, options=tuple(option(o) for o in built.options))


class OwnWording:
    """`inner` with `_Controls` among its params; everything else is the inner generator's."""

    def __init__(self, inner: Generator) -> None:
        self._inner = inner
        self.ref = inner.ref
        self.version = inner.version
        base = inner.ParamsModel
        self._params = create_model(base.__name__, __base__=(base, _Controls))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return self._params

    @property
    def DataModel(self) -> type[BaseModel]:
        return self._inner.DataModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return self._inner.ExtensionsModel

    @property
    def allowed_mechanics(self) -> Collection[str]:
        return self._inner.allowed_mechanics

    @property
    def allowed_scoring(self) -> Collection[str]:
        return self._inner.allowed_scoring

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return self._inner.check(key, response)

    def _rewords(self, params: BaseModel) -> bool:
        # A second pass would repeat `{prompt}` and `{say}` in a line the generator has already filled.
        return getattr(params, FIELD, False) and not getattr(self._inner, "words_itself", False)

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        own = self._inner.placeholders(params, data)
        return own | PLACEHOLDERS if self._rewords(params) else own

    def _allowed(
        self,
        controls: _Controls,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        """The inner generator's first round with none of `not_words` or `not_mistakes` in it, and no wrong tile whose
        picture also shows the answer (`pictured.clash`, which every round is held to). A kind of mistake that
        redrawing cannot lose (a trap every round has) is lost by drawing more tiles and leaving it off."""
        banned = set(controls.not_mistakes)

        def kept(built: BuiltRound) -> tuple[BuiltOption, ...]:
            return tuple(o for o in built.options if o.correct or o.distractor not in banned)

        clashed: tuple[str, str] | None = None
        count = step.choices  # None: the generator's own number of tiles, which there is no asking it to widen
        for extra in (0, 1, 2) if banned and count is not None else (0,):
            wider = step.model_copy(update={"choices": count + extra}) if extra and count is not None else step
            for _ in range(_DRAWS):  # the first draw is the one a seed always made; a refused one draws on
                built = self._inner.generate(ctx, params, data, wording, wider, rng)
                options = kept(built)
                if extra and count is not None:
                    if len(options) < count:
                        continue
                    spare = [o.id for o in options if not o.correct][count - 1 :]
                    built = replace(built, options=tuple(o for o in options if o.id not in spare))
                elif len(options) < len(built.options):
                    continue
                if controls.not_words and _shows(built, controls.not_words):
                    continue
                if controls.pictures:  # before the check: a picture given for a tile may be the answer's
                    built = _repictured(built, controls.pictures)
                if clashed := pictured.clash(built, controls.pictures):
                    continue
                return built
        if clashed:
            raise ValueError(
                f"The pictures of {clashed[0]!r} and {clashed[1]!r} show the same thing, so either could be the answer, "
                f"and {_DRAWS} draws gave no round without such a pair; use other words."
            )
        raise ValueError(f"No round in {_DRAWS} draws is free of not_words and not_mistakes; ask for less.")

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        # A caller may hand the inner generator's own params, which have none of them.
        controls = params if isinstance(params, _Controls) else _Controls()
        built = self._allowed(controls, ctx, params, data, wording, step, rng)
        if self._rewords(params):
            built = worded(built, wording)
        # After the wording, so that {explain} is the line the tile would otherwise have had.
        return _explained(built, controls.wrong_for) if controls.wrong_for else built
