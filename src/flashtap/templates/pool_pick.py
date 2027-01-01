"""Pool builders and spec validator for `flashtap.pool_pick@1` templates (zero templates in Git)."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from flashtap import distractors as dx
from flashtap import lexicon, picturecolours, wordsource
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
    read: bool = False  # the tiles are read out after the question (`quiet.READ_TILES`)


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


def coloured_things(top: int | None) -> tuple[Thing, ...]:
    """The picture words up to `top` whose drawing is one colour, with that colour. Not the shapes, which are named by
    their colour, nor a thing whose own name is one: "Which one is orange?" has two right meanings beside an orange."""
    known = picturecolours.fair()
    named = set(known.values())
    return tuple(
        replace(t, colour=known[t.picture])
        for t in lexicon.words().at(top)
        if t.picture in known and t.category != "shapes" and not named & set(" ".join(t.names).split())
    )


def painted_things(top: int | None) -> tuple[Thing, ...]:
    """The picture words up to `top` that strata-etch can give another colour, once for each. None where the browser
    has no strata-etch to ask: the bundled file cannot be repainted."""
    if not wordsource.drawn_by_etch():
        return ()
    paints = picturecolours.paints()
    named = set(picturecolours.askable())
    own = picturecolours.colours()
    return tuple(
        replace(t, colour=c, picture=f"{t.picture}{picturecolours.PAINTED}{c}")
        for t in lexicon.words().at(top)
        if t.category != "shapes" and not named & set(" ".join(t.names).split())
        for c in paints.get(t.picture, ())
        if c != own.get(t.picture)
    )


def _any_colour(rng: random.Random, pool: tuple[Thing, ...], choices: int, why: str) -> Scene:
    """One right thing, and every other a different thing in a colour told apart from it."""
    by_colour: dict[str, list[Thing]] = {}
    for t in pool:
        by_colour.setdefault(t.colour or "", []).append(t)

    def others(colour: str, without: str) -> dict[str, list[Thing]]:
        found: dict[str, list[Thing]] = {}
        for t in pool:
            if t.id != without and picturecolours.told_apart(colour, t.colour or ""):
                found.setdefault(t.id, []).append(t)
        return found

    colour = rng.choice([c for c in sorted(by_colour) if len(others(c, "")) >= choices])
    answer = rng.choice(by_colour[colour])
    wrong = [rng.choice(versions) for versions in rng.sample(list(others(colour, answer.id).values()), choices - 1)]
    shown = [(answer, ""), *((t, why) for t in wrong)]
    rng.shuffle(shown)
    return Scene(answer, shown)


def _thing_of_a_colour(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    pool = coloured_things(top)
    if painted := painted_things(top):
        return _any_colour(rng, (*pool, *painted), choices, why)
    by_colour: dict[str, list[Thing]] = {}
    for t in pool:
        by_colour.setdefault(t.colour or "", []).append(t)
    # The colour is drawn first: drawn by thing, a third of the rounds would ask for brown.
    others = {c: [t for t in pool if picturecolours.told_apart(c, t.colour or "")] for c in sorted(by_colour)}
    colour = rng.choice([c for c, ts in others.items() if len(ts) >= choices - 1])
    return _scene(rng, (answer := rng.choice(by_colour[colour]), *others[colour]), answer, choices, why)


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
    # One of the alike pictures may also be named with the odd one's sound (dad is a father, beside a fish). Drawn again
    # only then, so a board from a stored template is marked as it was shown.
    fits = {p for t in same for p in t.onsets}
    if fits & odd.onsets:
        fair = [t for t in others if not fits & t.onsets]
        near = [t for t in close if t in fair]
        odd = rng.choice((near if top == SIMILAR else []) or fair or others)
    given = same[0] if choices < 3 else None
    shown = [(odd, ""), *((t, dx.SAME_START) for t in same if t is not given)]
    rng.shuffle(shown)
    mates = {t.id: given or next(m for m in same if m is not t) for t, why_ in shown if why_}
    fields = {"given_word": given.word, "given_picture": given.picture} if given else {}
    return Scene(odd, shown, fields, "given" if given else "pair" if shared == 2 else "many", mates)


NEAR_FROM = 4  # the tiles from which Letters' wrong pictures may look or sound like the answer: its third step


def _letters(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    """A picture for a letter. With fewer than `NEAR_FROM` tiles (the first two steps) the names are read out and no
    wrong one starts with a letter that looks like the answer's or a sound close to it, so what is asked is the letter
    and not the picture or a fine difference. A picture with a second name on another sound is never used: a learner
    who says "peanut" for the nut is right about what they see."""
    del top, why
    words = lexicon.words().letter_words

    def twice_named(t: Thing) -> bool:
        return bool(t.aliases and t.ambiguous)

    # Left out after each draw, not before it, so a seed gives the answer it gave before they were: a board from a
    # stored template that was on a screen while this changed is marked as it was shown.
    answer = rng.choice(words)
    while twice_named(answer):
        answer = rng.choice(words)
    letter = answer.letter or ""
    phoneme = answer.onset.phoneme if answer.onset else ""
    others = [t for t in words if not t.starts_with(phoneme)]
    rng.shuffle(others)
    others = [t for t in others if not twice_named(t)]
    look = set(dx.confusable_graphemes(letter.lower()))
    near = set(dx.phonological_neighbours(phoneme))
    preferred = [(t, dx.CONFUSABLE_GRAPHEME) for t in others if t.onset and t.onset.grapheme in look]
    preferred += [(t, dx.PHONOLOGICAL_NEIGHBOUR) for t in others if t.onset and t.onset.phoneme in near]
    wanted = choices - 1
    early = choices < NEAR_FROM
    if early:
        close = {t for t, _ in preferred}
        others, preferred = [t for t in others if t not in close], []
    shown = dx.fill(rng, math.ceil(wanted / 2), preferred, [], {answer})
    shown += dx.fill(rng, wanted - len(shown), [], others, {answer, *(t for t, _ in shown)})
    both = [(answer, ""), *shown]
    rng.shuffle(both)
    return Scene(answer, both, {"answer_letter": letter}, read=early)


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
    "thing_of_a_colour",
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
    "thing_of_a_colour": (_thing_of_a_colour, ("",), ()),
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
