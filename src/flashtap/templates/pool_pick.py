"""Canonical Python definitions and pool builders for the 11 `flashtap.pool_pick@1` templates.

Replaces `src/flashtap/specs.py` and the 11 `src/flashtap/specs/*.toml` files so seeding, runtime generation,
review-kit metadata, and kit-source lookup require zero TOML reads.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.lexicon import Thing
from flashtap.templates.domains.start_sounds import SIMILAR, START_MOST, starters
from flashtap.templates.domains.starter import animal_things, shape_things

Text = str | dict[str, str]


@dataclass
class Scene:
    """What a pool drew: answer, shown `(Thing, distractor)` pairs, placeholder fields, variant, and odd-start mates."""

    answer: Thing
    shown: list[tuple[Thing, str]]
    fields: dict[str, str] = field(default_factory=dict[str, str])
    variant: str = ""
    mates: dict[str, Thing] = field(default_factory=dict[str, Thing])


def pick(rng: random.Random, pool: tuple[Thing, ...], answer: Thing, choices: int, why: str) -> list[tuple[Thing, str]]:
    """Return the answer and `choices - 1` distinct non-confusable items from `pool`, shuffled."""
    others = [t for t in pool if t.id != answer.id]
    clear = [t for t in others if not t.confusable(answer)]
    others = clear if len(clear) >= choices - 1 else others
    shown = [(answer, ""), *((t, why) for t in rng.sample(others, min(choices - 1, len(others))))]
    rng.shuffle(shown)
    return shown


def _scene(rng: random.Random, pool: tuple[Thing, ...], answer: Thing, choices: int, why: str) -> Scene:
    return Scene(answer, pick(rng, pool, answer, choices, why))


def _one_category(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    pool = rng.choice(lexicon.words().pools(top, choices))
    return _scene(rng, pool, rng.choice(pool), choices, why)


def _one_category_heard(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    scene = _one_category(rng, top, choices, why)
    scene.fields["sentence"] = f"{rng.choice(scene.answer.sentences)} " if scene.answer.sentences else ""
    return scene


def _one_of_a_colour(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del top
    shapes = lexicon.words().shapes
    answer = rng.choice(shapes)
    pool = tuple(t for t in shapes if t.colour != answer.colour or t is answer)
    return _scene(rng, pool, answer, choices, why)


def _all_shapes(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del top
    pool = lexicon.words().shapes
    return _scene(rng, pool, rng.choice(pool), choices, why)


def _by_sound(words: tuple[Thing, ...]) -> dict[str, list[Thing]]:
    by_sound: dict[str, list[Thing]] = {}
    for t in words:
        if t.onset:
            by_sound.setdefault(t.onset.phoneme, []).append(t)
    return by_sound


def _cue_fields(cue: Thing) -> dict[str, str]:
    return {
        "cue_word": cue.word,
        "cue_a": cue.a,
        "cue_label": cue.label,
        "cue_capital": cue.word.capitalize(),
        "cue_picture": cue.picture,
    }


def _same_sound(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del top, why
    words = starters()
    by_sound = _by_sound(words)
    cue = rng.choice([t for t in words if t.onset and len(by_sound[t.onset.phoneme]) >= 2])
    sound = cue.onset.phoneme if cue.onset else ""
    answer = rng.choice([t for t in by_sound[sound] if t is not cue])
    others = sorted((t for t in words if t.onset and not t.starts_with(sound)), key=lambda t: t.id)
    near = set(dx.phonological_neighbours(sound))
    preferred = [(t, dx.PHONOLOGICAL_NEIGHBOUR) for t in others if t.onset and t.onset.phoneme in near]
    rng.shuffle(preferred)
    wanted = choices - 1
    wrong = dx.fill(rng, math.ceil(wanted / 2), preferred, [], {answer, cue})
    wrong += dx.fill(rng, wanted - len(wrong), [], others, {answer, cue, *(t for t, _ in wrong)})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return Scene(answer, shown, {**_cue_fields(cue), "sound_line": f"/{sound}/"})


def _same_start(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del top, why
    words = starters()
    by_sound = _by_sound(words)
    sound = rng.choice(sorted(p for p, ts in by_sound.items() if len(ts) >= 2))
    cue, answer = rng.sample(by_sound[sound], 2)
    wrong = rng.sample(
        sorted((t for t in words if t.onset and not t.starts_with(sound)), key=lambda t: t.id),
        min(choices, START_MOST) - 1,
    )
    shown = [(answer, ""), *((t, dx.RANDOM) for t in wrong)]
    rng.shuffle(shown)
    return Scene(answer, shown, _cue_fields(cue))


def _odd_start(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del why
    words = starters()
    by_sound = _by_sound(words)
    shared = 2 if choices < 3 else min(choices, START_MOST) - 1
    sound = rng.choice(sorted(p for p, ts in by_sound.items() if len(ts) >= shared))
    same = rng.sample(by_sound[sound], shared)
    others = sorted((t for t in words if t.onset and not t.starts_with(sound)), key=lambda t: t.id)
    close = [t for t in others if t.onset and t.onset.phoneme in dx.phonological_neighbours(sound)]
    odd = rng.choice(close if top == SIMILAR and close else others)
    given = same[0] if choices < 3 else None
    shown = [(odd, ""), *((t, dx.SAME_START) for t in same if t is not given)]
    rng.shuffle(shown)
    mates = {t.id: given or next(m for m in same if m is not t) for t, why_ in shown if why_}
    fields = {"given_word": given.word, "given_picture": given.picture} if given else {}
    return Scene(odd, shown, fields, "given" if given else "pair" if shared == 2 else "many", mates)


def _letters(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del top, why
    words = lexicon.words()
    answer = rng.choice(words.letter_words)
    letter = answer.letter or ""
    phoneme = answer.onset.phoneme if answer.onset else ""
    others = [t for t in words.letter_words if not t.starts_with(phoneme)]
    rng.shuffle(others)
    look = set(dx.confusable_graphemes(letter.lower()))
    near = set(dx.phonological_neighbours(phoneme))
    preferred = [(t, dx.CONFUSABLE_GRAPHEME) for t in others if t.onset and t.onset.grapheme in look]
    preferred += [(t, dx.PHONOLOGICAL_NEIGHBOUR) for t in others if t.onset and t.onset.phoneme in near]
    wanted = choices - 1
    shown = dx.fill(rng, math.ceil(wanted / 2), preferred, [], {answer})
    shown += dx.fill(rng, wanted - len(shown), [], others, {answer, *(t for t, _ in shown)})
    both = [(answer, ""), *shown]
    rng.shuffle(both)
    return Scene(answer, both, {"answer_letter": letter})


def _same_picture(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del top
    pictures = animal_things()
    answer = rng.choice(pictures)
    shown = [(answer, ""), *((t, why) for t in rng.sample([t for t in pictures if t is not answer], choices - 1))]
    rng.shuffle(shown)
    return Scene(answer, shown, {"cue_picture": answer.picture})


def _same_colour(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del top
    pool = shape_things()
    seen = rng.choice(pool)
    twins = [t for t in pool if t.colour == seen.colour and t is not seen]
    answer = rng.choice(twins) if choices >= 3 and twins else seen
    by_colour: dict[str, list[Thing]] = {}
    for t in pool:
        if t.colour and t.colour != seen.colour:
            by_colour.setdefault(t.colour, []).append(t)
    firsts = [rng.choice(by_colour[c]) for c in rng.sample(sorted(by_colour), min(choices - 1, len(by_colour)))]
    rest = [t for ts in by_colour.values() for t in ts if t not in firsts]
    wrong = firsts + rng.sample(rest, choices - 1 - len(firsts))
    shown = [(answer, ""), *((t, why) for t in wrong)]
    rng.shuffle(shown)
    return Scene(answer, shown, {"cue_picture": seen.picture})


def _same_shape(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    del top
    pool = shape_things()
    seen = rng.choice([t for t in pool if sum(o.shape != t.shape for o in pool) >= choices - 1])
    twins = [t for t in pool if t.shape == seen.shape and t is not seen]
    answer = rng.choice(twins) if choices >= 3 and twins else seen
    others = [t for t in pool if t.shape != seen.shape]
    rng.shuffle(others)
    others.sort(key=lambda t: not (choices >= 3 and t.colour == seen.colour))
    kinds: list[Thing] = []
    for t in others:
        if all(k.shape != t.shape for k in kinds):
            kinds.append(t)
    wrong = (kinds + [t for t in others if t not in kinds])[: choices - 1]
    shown = [(answer, ""), *((t, why) for t in wrong)]
    rng.shuffle(shown)
    return Scene(answer, shown, {"cue_picture": seen.picture})


MATE_POOLS = ("odd_start",)
WITH_DISTRACTOR = (
    "one_category",
    "one_category_heard",
    "one_of_a_colour",
    "all_shapes",
    "same_picture",
    "same_colour",
    "same_shape",
)
Pool = Callable[[random.Random, "int | None", int, str], Scene]
POOLS: dict[str, tuple[Pool, tuple[str, ...], tuple[str, ...]]] = {
    "one_category": (_one_category, ("",), ()),
    "one_category_heard": (_one_category_heard, ("",), ("sentence",)),
    "one_of_a_colour": (_one_of_a_colour, ("",), ()),
    "all_shapes": (_all_shapes, ("",), ()),
    "same_sound": (_same_sound, ("",), ("cue_word", "cue_a", "cue_label", "cue_capital", "cue_picture", "sound_line")),
    "same_start": (_same_start, ("",), ("cue_word", "cue_a", "cue_label", "cue_capital", "cue_picture")),
    "odd_start": (_odd_start, ("given", "pair", "many"), ("given_word", "given_picture")),
    "letters": (_letters, ("",), ("answer_letter",)),
    "same_picture": (_same_picture, ("",), ("cue_picture",)),
    "same_colour": (_same_colour, ("",), ("cue_picture",)),
    "same_shape": (_same_shape, ("",), ("cue_picture",)),
}


class _Tile:
    word = picture = a = label = colour = letter = "x"


class _Probe:
    def __init__(self, names: tuple[str, ...]) -> None:
        self.tile = _Tile()
        self.fields = dict.fromkeys(names, "x")


def _all(text: Text) -> list[str]:
    return list(text.values()) if isinstance(text, dict) else [text]


def fill(template: str, t: Thing | _Tile, fields: dict[str, str] | None = None) -> str:
    return template.format(
        word=t.word,
        picture=t.picture,
        a=t.a,
        label=t.label,
        colour=t.colour or "",
        COLOUR=(t.colour or "").upper(),
        letter=t.letter or "",
        **(fields or {}),
    )


class PoolPickSpec(BaseModel):
    """Canonical definition for one `flashtap.pool_pick@1` template (replacing `src/flashtap/specs/*.toml`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: str
    pool: str
    prompt: Text
    show: Text
    success: str
    say: Text = ""
    lead: tuple[str, ...] = ()
    wrong: str = "No, that's {a}."
    distractor: str = ""
    read_aloud: bool = False
    say_on_hover: bool = False
    names: Literal["told", "inferred", "unnamed"] = "told"

    @model_validator(mode="after")
    def _known(self) -> PoolPickSpec:
        if self.pool not in POOLS:
            raise ValueError(f"pool_pick {self.mode}: {self.pool!r} is not a pool")
        _, variants, extra = POOLS[self.pool]
        if self.distractor and not isinstance(getattr(dx, self.distractor.upper(), None), str):
            raise ValueError(f"pool_pick {self.mode}: {self.distractor!r} is not a distractor constant")
        if not self.distractor and self.pool in WITH_DISTRACTOR:
            raise ValueError(f"pool_pick {self.mode}: pool {self.pool} needs a distractor")
        if self.distractor and self.pool not in WITH_DISTRACTOR:
            raise ValueError(f"pool_pick {self.mode}: pool {self.pool} takes no distractor")
        names = (*extra, "answer_word", "answer_label")
        probe = _Probe(names)
        wrong_probe = _Probe((*names, "mate_word") if self.pool in MATE_POOLS else names)
        for name, text in (("prompt", self.prompt), ("show", self.show), ("say", self.say)):
            if isinstance(text, dict) and set(text) != set(variants):
                raise ValueError(f"pool_pick {self.mode}: {name} variants mismatch {variants}")
            if isinstance(text, str) and len(variants) > 1 and text:
                raise ValueError(f"pool_pick {self.mode}: {name} must give wording for each of {variants}")
        templates = [(self.success, probe), (self.wrong, wrong_probe)]
        templates += [(t, probe) for t in [*self.lead, *_all(self.prompt), *_all(self.show), *_all(self.say)]]
        for template, p in templates:
            try:
                fill(template, p.tile, p.fields)
            except (KeyError, IndexError, ValueError) as e:
                raise ValueError(
                    f"pool_pick {self.mode}: the template {template!r} is not one the fields fill in ({e})"
                ) from e
        return self


POOL_PICK_SPECS: Mapping[str, PoolPickSpec] = {
    s.mode: s
    for s in (
        PoolPickSpec(
            mode="colours",
            pool="one_of_a_colour",
            names="told",
            prompt="Which one is {colour}?",
            show="{COLOUR}",
            success="Yes! That one is {colour}.",
            wrong="No, that's {a}.",
            distractor="same_category",
        ),
        PoolPickSpec(
            mode="hear_find",
            pool="one_category_heard",
            names="told",
            prompt="Listen, then tap the picture.",
            say="{sentence}Find the {word}.",
            show="🔊",
            success="Yes! You found the {word}.",
            wrong="No, that's {a}.",
            distractor="same_category",
        ),
        PoolPickSpec(
            mode="letters",
            pool="letters",
            names="inferred",
            prompt="What starts with the letter {answer_letter}?",
            show="{answer_letter}",
            success="Yes! {answer_label} starts with {answer_letter}.",
            wrong="No, {label} starts with {letter}. Find the one that starts with {answer_letter}.",
        ),
        PoolPickSpec(
            mode="matching",
            pool="one_category",
            names="told",
            prompt="Where is the {word}?",
            show="",
            success="Yes! You found the {word}.",
            wrong="Not quite. Listen again and have another look.",
            distractor="same_category",
        ),
        PoolPickSpec(
            mode="odd_start",
            pool="odd_start",
            names="inferred",
            read_aloud=True,
            say_on_hover=True,
            success="Yes! {answer_word} starts with a different sound.",
            wrong="No, {word} and {mate_word} start the same. Find the one that starts differently.",
            prompt={
                "given": "Which one starts differently from {given_word}?",
                "pair": "Which one starts with a different sound?",
                "many": "Which one starts with a different sound?",
            },
            say={
                "given": "Which one starts differently from {given_word}? {given_word}.",
                "pair": "Listen to how each one starts. Two of them start the same. Which one starts with a different sound?",
                "many": "Listen to how each one starts. Which one starts with a different sound?",
            },
            show={
                "given": "{given_picture}",
                "pair": "noto:musical-note",
                "many": "noto:musical-note",
            },
        ),
        PoolPickSpec(
            mode="same_colour",
            pool="same_colour",
            names="unnamed",
            prompt="Find the same colour.",
            show="{cue_picture}",
            success="Yes! That's the same colour.",
            distractor="random",
        ),
        PoolPickSpec(
            mode="same_picture",
            pool="same_picture",
            names="unnamed",
            prompt="Find the same one.",
            show="{cue_picture}",
            success="Yes! That's the same.",
            distractor="random",
        ),
        PoolPickSpec(
            mode="same_shape",
            pool="same_shape",
            names="unnamed",
            prompt="Find the same shape.",
            show="{cue_picture}",
            success="Yes! That's the same shape.",
            distractor="random",
        ),
        PoolPickSpec(
            mode="same_sound",
            pool="same_sound",
            names="inferred",
            prompt="What starts with the same sound as {cue_word}?",
            lead=("This is {cue_a}.", "Listen to how {cue_word} starts."),
            say="This is {cue_a}. {cue_capital} starts with {sound_line}. What else starts with {sound_line}?",
            show="{cue_picture}",
            success="Yes! {answer_label} and {cue_word} start the same.",
            wrong="No, that's {a}. Listen again for {sound_line}.",
        ),
        PoolPickSpec(
            mode="same_start",
            pool="same_start",
            names="inferred",
            prompt="Which one starts like {cue_word}?",
            say="{cue_label}. Which one starts like {cue_word}?",
            show="{cue_picture}",
            success="Yes! {answer_label} and {cue_word} start the same.",
            read_aloud=True,
            say_on_hover=True,
            wrong="No, that's {a}. Listen for how {cue_word} starts.",
        ),
        PoolPickSpec(
            mode="shapes",
            pool="all_shapes",
            names="told",
            prompt="Find the {word}.",
            show="{picture}",
            success="Yes! You found the {word}.",
            wrong="No, that's {a}.",
            distractor="same_category",
        ),
    )
}
