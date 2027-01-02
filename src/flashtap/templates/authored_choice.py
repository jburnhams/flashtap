"""`flashtap.authored_choice`: questions the template writes itself, each with one right written answer.

For a skill that is a choice between written answers and has no generator of its own (grammar, spelling rules, science
questions). `params.one_of` is the pool a round's seed draws from. Nothing checks that an answer is true: the author and
the round review do.
"""

from __future__ import annotations

import random
import re
from collections.abc import Mapping
from dataclasses import replace
from typing import Annotated, Any, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    EmptyModel,
    PooledParams,
    Step,
    VerificationContext,
    Wording,
    drawn,
)

from flashtap import pictured
from flashtap.mechanics import Drawing, GroupsDisplay, PictureRowDisplay, PlateDisplay, RowsDisplay, TakeAwayDisplay
from flashtap.templates.helpers import strip_display_prefixes
from flashtap.templates.quiet import QUIET_TILES, look_alike
from flashtap.templates.registry import picture_or_none, response_option
from flashtap.templates.worded import PLACEHOLDERS, worded

Answer = Annotated[str, Field(min_length=1, max_length=60)]

# The displays made of pictures. `sentence` is words, which `question` has, and `arranged` needs a place worked out for
# every thing.
CountedPictures = Annotated[
    PictureRowDisplay | RowsDisplay | GroupsDisplay | PlateDisplay | TakeAwayDisplay, Field(discriminator="kind")
]


def _counted(display: CountedPictures) -> list[str]:
    """Every picture `display` draws."""
    match display:
        case TakeAwayDisplay():
            return [item.picture for item in display.items]
        case GroupsDisplay():
            return [ref for group in display.groups for ref in group]
        case RowsDisplay():
            return [ref for row in display.rows for ref in row]
        case _:
            return list(display.items)


# Pictures with rules of their own (a circuit's wires, a key's branches) that only their own generators check.
OWN_GENERATOR = frozenset({"book", "food_web", "particles", "daylight", "globe", "circuit", "key"})


class AuthoredChoiceParams(PooledParams):
    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str = Field(min_length=1, max_length=200, description="The line printed above the tiles.")
    say: str = Field(default="", max_length=300, description="Spoken instead of `question`; never name the answer.")
    hear: str = Field(default="", max_length=300, description="What the replay button says, for a heard round.")
    answer: Answer = Field(description="The one right tile.")
    others: tuple[Answer, ...] = Field(
        min_length=1,
        max_length=5,
        description="Wrong tiles. A step's own `choices` (not a param) says how many tiles show; without it, all.",
    )
    picture: str = Field(default="", description="A picture above the question, such as `noto:cat` or `picture:kite`.")
    drawing: Drawing | None = Field(
        default=None,
        description="A maths picture above the tiles in place of `picture`, by its `kind`: `ten_frame`, `number_line`, "
        "`array`, `groups` (dots), `base_ten`, `tally`, `pictogram`, `bond`, `coins`, `length`, `fill` and the rest of "
        "the board's own. It must agree with the answer: nothing checks it.",
    )
    things: CountedPictures | None = Field(
        default=None,
        description="Pictures of things to count above the tiles in place of `picture`: "
        '`{"kind": "picture_row", "items": ["noto:cat", "noto:cat"]}`, or `rows`, `groups`, `plate` (five at most) or '
        "`take_away` (each item with `gone` when crossed out).",
    )
    drawings: dict[str, Drawing] = Field(
        default_factory=dict,
        description="A maths picture drawn on a tile in place of its text, by that text: for every tile, or none. The "
        "text is still what the tile is called.",
    )
    pictures: dict[str, str] = Field(
        default_factory=dict,
        description="A picture drawn on a tile in place of its text, by that text, for a learner who cannot read yet: give every tile one "
        "or none, or the odd one out is a clue. Tiles are also read aloud where a step's aids `read_aloud` or "
        "`say_on_hover` are on, so printed tiles need not be read; printed tiles that are near spellings of the "
        "answer (`cities` | `citys`) are never read before the tap.",
    )
    highlight: str = Field(
        default="",
        max_length=60,
        description="Part of `question` to mark, for a question about some letters: the word with the letters in square "
        "brackets, such as `u[s]ual`, or without brackets to mark all of it.",
    )
    why: str = Field(default="", max_length=200, description="Why the answer is right, said after it is tapped.")
    hint: str = Field(
        default="",
        max_length=200,
        description="Said after a wrong tap: the rule or clue that helps, without naming the answer.",
    )
    hints: dict[str, str] = Field(
        default_factory=dict,
        description="A hint for one wrong tile, by its text, where wrong tiles have different faults; `hint` for the rest.",
    )

    said: dict[str, str] = Field(
        default_factory=dict,
        description="How the right and wrong lines name a tile whose text does not read aloud well (such as `|||||`), "
        "by that text. The tile itself is printed, and read aloud, as written.",
    )

    @model_validator(mode="after")
    def _tiles_differ(self) -> Self:
        # Case counts: `monday` against `Monday` is the question in a capital-letter round.
        tiles = (self.answer, *self.others)
        if len(set(tiles)) != len(tiles):
            raise ValueError("`answer` and `others` must all be different.")
        if self.picture and picture_or_none(self.picture) is None:
            raise ValueError("`picture` is one name with its set, such as `noto:cat` or `picture:kite`.")
        if self.pictures and set(self.pictures) != set(tiles):
            raise ValueError("`pictures` gives a picture for every tile, by its text, or for none.")
        if any(picture_or_none(ref) is None for ref in self.pictures.values()):
            raise ValueError("Each of `pictures` is one name with its set, such as `noto:cat` or `picture:kite`.")
        if sum(map(bool, (self.picture, self.drawing, self.things))) > 1:
            raise ValueError("Give one of `picture`, `drawing` and `things`: only one is drawn above the tiles.")
        own = {d.kind for d in (self.drawing, *self.drawings.values()) if d} & OWN_GENERATOR
        if own:
            raise ValueError(
                f"Not drawn here: {', '.join(sorted(own))}. Use the generator made for it, which checks its picture."
            )
        if self.hear and (self.drawing or self.things):
            raise ValueError("`hear` is played by tapping the big picture, so it takes no `drawing` or `things`.")
        counted = _counted(self.things) if self.things else []
        if self.things and not counted and self.things.kind != "plate":
            raise ValueError("`things` has nothing to count: an empty `plate` is how none at all is drawn.")
        if any(picture_or_none(ref) is None for ref in counted):
            raise ValueError("Each of `things` is one name with its set, such as `noto:cat` or `picture:kite`.")
        if self.drawings and set(self.drawings) != set(tiles):
            raise ValueError("`drawings` gives a drawing for every tile, by its text, or for none.")
        if self.drawings and self.pictures:
            raise ValueError("Tiles are drawn from `pictures` or from `drawings`, not both.")
        if unknown := sorted(set(self.said) - set(tiles)):
            raise ValueError(f"`said` names tiles that are not there: {', '.join(unknown)}.")
        stray = sorted(set(self.hints) - set(self.others))
        if stray:
            raise ValueError(f"`hints` names tiles that are not in `others`: {', '.join(stray)}.")
        if self.highlight:
            word = self.highlight.replace("[", "").replace("]", "")
            brackets = re.sub(r"[^\[\]]", "", self.highlight)
            if not word or brackets not in ("", "[]") or "[]" in self.highlight:
                raise ValueError(
                    "`highlight` is a piece of `question` with at most one marked part, such as `u[s]ual`."
                )
            if self.question.count(word) != 1:
                raise ValueError(
                    f"`highlight` is in `question` exactly once; `{word}` is in it {self.question.count(word)} times."
                )
        return self


def _quoted(tile: str, *, right: bool) -> str:
    """The spoken line naming `tile` as right or wrong. The tile is quoted, so that "are not" is heard as the answer
    and not as part of the sentence ("Yes, are not."). A tile with its own end stop is a sentence or a question, so it
    follows a colon."""
    if tile.endswith((".", "!", "?")):
        return f"Yes, that is right: {tile}" if right else f"Not this one: {tile}"
    # A tile that trails off in a comma would pause inside the quote.
    return f"“{tile.rstrip(',;:') or tile}” is {'right' if right else 'not right'}."


def _paused(line: str) -> str:
    """`line` as it is said: a printed gap (`___`) is a pause, not the word "blank" ("I ate blank biscuit") and not a
    run of underscores. "..." ends a clip (`voice.segments`), so the pause is real in the recorded voice too."""
    # An ending stuck to a gap ("___s") goes with it, since alone it is read as a letter's name. Anything else
    # stuck to one is a unit or digits ("___cm", "___000") and is still said.
    # Spaced only where a gap was: an ellipsis the author wrote keeps the clip already made for it.
    gap = r"[ \t]*_{2,}(?:(?:s|es|d|ed|ing|er|est|ly)(?![A-Za-z0-9]))?[.…]*"
    said = re.sub(gap, lambda m: " ... " if line[m.end() : m.end() + 1].isalnum() else " ...", line)
    return said.strip() if said != line else line


def _said_with_pauses(built: BuiltRound) -> BuiltRound:
    """Every spoken line of `built` with its gaps paused, wherever it came from: the question, `say`, `hear`, a hint."""
    return replace(
        built,
        say=_paused(built.say),
        hear=_paused(built.hear),
        lead=tuple(_paused(line) for line in built.lead),
        options=tuple(replace(o, feedback=_paused(o.feedback)) for o in built.options),
        done_feedback=_paused(built.done_feedback),
    )


def _names_tiles(line: object) -> bool:
    return "{answer}" in str(line) or "{tapped}" in str(line)


class AuthoredChoiceGenerator:
    ref = "flashtap.authored_choice"
    version = 1
    words_itself = True

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return AuthoredChoiceParams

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
        p = drawn(cast("AuthoredChoiceParams", params), rng)
        choices = step.choices or 1 + len(p.others)
        tiles = [p.answer, *rng.sample(p.others, min(choices - 1, len(p.others)))]
        rng.shuffle(tiles)
        # A tile that is a sentence brings its own stop.
        right = _quoted(p.said.get(p.answer) or p.answer, right=True)
        # The line has already said it is right.
        why = re.sub(r"^Yes[.!,]\s+", "", p.why)
        right += f" {why[:1].upper()}{why[1:]}" if why else ""

        def wrong(text: str) -> str:
            # A tile may be a sentence or a capitalised phrase, so it is quoted by its own stop and not run on.
            said = _quoted(p.said.get(text) or text, right=False)
            # A hint is enough to go on with: the whole question again after it is too long to listen to.
            return f"{said} {p.hints.get(text) or p.hint or f'Have another go. {p.question}'}"

        options = tuple(
            BuiltOption(
                id=f"o{i}",
                label=text,
                word=text,  # printed on a tile with no picture, so it can never be the `said` form
                picture=picture_or_none(p.pictures.get(text, "")),
                correct=text == p.answer,
                feedback=right if text == p.answer else wrong(text),
            )
            for i, text in enumerate(tiles)
        )
        answer = next(o.id for o in options if o.correct)
        picture = picture_or_none(p.picture)
        built = BuiltRound(
            prompt=p.question,
            say=p.say or p.question,
            hear=p.hear,
            pictures=(picture,) if picture else (),
            options=options,
            answer=answer,
            key={"option": answer, "word": p.answer},
            target_word=p.answer,
            # `hear` is played by tapping the big picture, so a round with no picture shows the speaker to tap. The
            # picture is in `show` as well: a template with a built-in kind's id is drawn from that alone.
            stimulus=({"mark": p.highlight} if p.highlight else {})
            | ({"drawing": p.drawing.model_dump(mode="json")} if p.drawing else {})
            | ({"display": strip_display_prefixes(p.things.model_dump(mode="json"))} if p.things else {})
            | (
                {"option_drawings": {o.id: p.drawings[o.word].model_dump(mode="json") for o in options}}
                if p.drawings
                else {}
            )
            | ({"show": shown} if (shown := picture or ("noto:speaker-high-volume" if p.hear else "")) else {})
            # Tiles drawn as pictures show no spelling, and need their names said.
            | (
                {QUIET_TILES: True}
                if not (p.pictures or p.drawings) and look_alike(p.answer, [t for t in tiles if t != p.answer])
                else {}
            ),
        )
        if clashed := pictured.clash(built, p.pictures):
            raise ValueError(
                f"The pictures of {clashed[0]!r} and {clashed[1]!r} show the same thing, so either could be the answer."
            )
        # A template has one `wording` for every question in the pool: its heading would hide what is asked, so it
        # replaces the question only by carrying it in `{prompt}`.
        if "{prompt}" not in str(wording.prompt):
            wording = wording.model_copy(update={"prompt": "", "say": ""})
        # Likewise one `success` or `wrong` line would hide each question's own `why` and hints, unless it says what was
        # tapped or what is right.
        if p.why and not _names_tiles(wording.success):
            wording = wording.model_copy(update={"success": ""})
        if (p.hint or p.hints) and not _names_tiles(wording.wrong):
            wording = wording.model_copy(update={"wrong": ""})
        return _said_with_pauses(worded(built, wording))

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        chosen = response_option(response)
        right = chosen is not None and chosen == key.get("option")
        return Verdict(True, 1.0) if right else Verdict(False, 0.0)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return None
