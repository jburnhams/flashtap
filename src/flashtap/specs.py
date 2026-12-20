"""Kinds of round described by a spec file (`src/flashtap/specs/*.toml`) instead of by a function of their own.

A spec holds what a reviewer or an editor changes: the wording (prompt, what the big picture shows, the success line and
the line for a wrong tap), the pool the answer comes from and the name of the rule that made each wrong tile. The code
holds what is logic: the pools (`POOLS`, each drawing from the seeded generator in a fixed order, so a spec makes the same
round as the function it replaced for the same seed: tests/unit/test_specs.py checks it against recorded hashes,
scripts/spec_parity.py) and the one board each `shape` makes. A new kind of pool or board is code; a new kind that uses
them is a file. `rounds.TEMPLATES` still declares the kind (version, mechanic, skills, steps) and names its builder
`specs.builder("<mode>")`.

Templates are filled in with the answer: `{word}` `{picture}` `{a}` ("a cow") `{label}` `{colour}` `{COLOUR}` (shapes only)
`{letter}` (a letter tile), `{answer_word}` and `{answer_label}` (the answer, which the tile line may name too), and the
fields the pool names (`POOLS`). A wrong tile's line is filled in with that tile's own picture word, and may also name
`{mate_word}` in a pool that gives a wrong tile a mate (`MATE_POOLS`). A change to a spec's wording that changes a round is
a new template version, as for any kind.
"""

import math
import os
import random
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.kinds.start_sounds import SIMILAR, START_MOST, starters
from flashtap.kinds.starter import animal_things, shape_things
from flashtap.lexicon import Thing
from flashtap.mechanics import Option

SPEC_DIR = Path(__file__).with_name("specs")
Build = Callable[[random.Random, int, "int | None"], Body]
Text = (
    str | dict[str, str]
)  # a template, or one template for each variant the pool says (the "given" and "pair" of a question)


@dataclass
class Scene:
    """What a pool drew: the answer, the tiles with the rule that made each wrong one, and what the templates may name
    besides a tile's own word (`fields`), the variant of the wording this round takes and, for a wrong tile, the picture
    word it was drawn with (`mates`)."""

    answer: Thing
    shown: list[tuple[Thing, str]]
    fields: dict[str, str] = field(default_factory=dict[str, str])
    variant: str = ""
    mates: dict[str, Thing] = field(default_factory=dict[str, Thing])


def pick(rng: random.Random, pool: tuple[Thing, ...], answer: Thing, choices: int, why: str) -> list[tuple[Thing, str]]:
    """The answer and `choices - 1` others from `pool`, shuffled; the others are named `why`. Callers pass a pool that
    holds no second right answer."""
    others = [t for t in pool if t.id != answer.id]
    clear = [t for t in others if not t.confusable(answer)]  # no wrong tile a learner could fairly call the answer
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
    """One category as `one_category`, then, if the answer has sentences, one picked by the seed to be said first."""
    scene = _one_category(rng, top, choices, why)
    scene.fields["sentence"] = f"{rng.choice(scene.answer.sentences)} " if scene.answer.sentences else ""
    return scene


def _one_of_a_colour(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    shapes = lexicon.words().shapes
    answer = rng.choice(shapes)
    pool = tuple(t for t in shapes if t.colour != answer.colour or t is answer)
    return _scene(rng, pool, answer, choices, why)


def _all_shapes(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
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
    """A picture named and one that starts with the same sound among others, the neighbours of that sound first."""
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
    """A picture shown and one that starts the same way among pictures that do not, none of the letters."""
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
    """Pictures that start the same and one that does not (two to pick from: one of the pair is shown as the cue)."""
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
    """A letter named and the picture whose word starts with it: the pictures whose letters look like it (b, p, q for d)
    or whose sounds are its neighbours come first among the wrong ones, half at most."""
    words = lexicon.words()
    answer = rng.choice(words.letter_words)
    letter = answer.letter or ""
    phoneme = answer.onset.phoneme if answer.onset else ""
    others = [t for t in words.letter_words if not t.starts_with(phoneme)]  # never a second right word, under any name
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
    pictures = animal_things()
    answer = rng.choice(pictures)
    shown = [(answer, ""), *((t, why) for t in rng.sample([t for t in pictures if t is not answer], choices - 1))]
    rng.shuffle(shown)
    return Scene(answer, shown, {"cue_picture": answer.picture})


def _same_colour(rng: random.Random, top: int | None, choices: int, why: str) -> Scene:
    """A shape shown and a shape of its colour: from three tiles another shape of that colour where there is one, so the
    step up asks for the colour and not the picture. Every wrong tile a colour of its own while there are colours enough."""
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
    """A shape shown and a shape of its kind: from three tiles the right one is in another colour, beside a wrong one in
    the shown colour where there is one, so the step up asks for the shape and not the colour."""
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


MATE_POOLS = ("odd_start",)  # pools whose wrong tiles have a `mate_word`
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
# Each pool, with the variants of wording it can ask for ("" when it has one wording) and the fields its templates may name.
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


class PickSpec(BaseModel):
    """A one-tap round: a picture word asked for among others (shape `pick_picture`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: str
    shape: Literal["pick_picture"]
    pool: str
    prompt: Text
    show: Text
    success: str
    say: Text = ""  # empty: the prompt is said
    lead: tuple[str, ...] = ()  # the question's premise, set out first
    wrong: str = "No, that's {a}."
    distractor: str = ""  # the generator that chose the wrong tiles, for a pool that uses one
    read_aloud: bool = False  # the tiles are read out when the round is shown
    say_on_hover: bool = False  # a tile is said when it is touched
    # How the learner meets the pictures' names (docs/words.md "Other names"): `told` the word is said, so it alone is the
    # answer and no wrong tile may go by that name; `inferred` the learner names the pictures themselves, so every name a
    # picture goes by counts (a sound question takes any alias's first sound); `unnamed` the round matches by look.
    names: Literal["told", "inferred", "unnamed"] = "told"

    @model_validator(mode="after")
    def _known(self) -> "PickSpec":
        if self.pool not in POOLS:
            raise ValueError(f"spec {self.mode}: {self.pool!r} is not a pool (one of {', '.join(POOLS)})")
        _, variants, extra = POOLS[self.pool]
        if self.distractor and not isinstance(getattr(dx, self.distractor.upper(), None), str):
            raise ValueError(f"spec {self.mode}: {self.distractor!r} is not one of the distractor generators")
        if not self.distractor and self.pool in WITH_DISTRACTOR:
            raise ValueError(f"spec {self.mode}: the pool {self.pool} needs a `distractor`")
        if self.distractor and self.pool not in WITH_DISTRACTOR:
            raise ValueError(
                f"spec {self.mode}: the pool {self.pool} chooses its own wrong tiles, so it takes no `distractor`"
            )
        names = (*extra, "answer_word", "answer_label")
        probe = _Probe(names)
        wrong_probe = _Probe((*names, "mate_word") if self.pool in MATE_POOLS else names)
        texts: list[tuple[str, Text]] = [("prompt", self.prompt), ("show", self.show), ("say", self.say)]
        for name, text in texts:
            if isinstance(text, dict) and set(text) != set(variants):
                raise ValueError(f"spec {self.mode}: {name} must give one wording for each of {', '.join(variants)}")
            if isinstance(text, str) and len(variants) > 1 and text:
                raise ValueError(f"spec {self.mode}: {name} must give one wording for each of {', '.join(variants)}")
        templates = [(self.success, probe), (self.wrong, wrong_probe)]
        templates += [(t, probe) for t in [*self.lead, *_all(self.prompt), *_all(self.show), *_all(self.say)]]
        for template, p in templates:
            try:
                fill(template, p.tile, p.fields)  # a field that does not exist fails here, not in a round
            except (KeyError, IndexError, ValueError) as e:
                raise ValueError(
                    f"spec {self.mode}: the template {template!r} is not one the fields fill in ({e})"
                ) from e
        return self


def _all(text: Text) -> list[str]:
    return list(text.values()) if isinstance(text, dict) else [text]


def _text(text: Text, variant: str) -> str:
    return text[variant] if isinstance(text, dict) else text


class _Tile:
    """Stands in for a picture word to check a template names only fields there are."""

    word = picture = a = label = colour = letter = "x"


class _Probe:
    def __init__(self, names: tuple[str, ...]) -> None:
        self.tile = _Tile()
        self.fields = dict.fromkeys(names, "x")


def fill(template: str, t: "Thing | _Tile", fields: dict[str, str] | None = None) -> str:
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


def build_pick(spec: PickSpec, rng: random.Random, choices: int, top: int | None) -> Body:
    scene = POOLS[spec.pool][0](rng, top, choices, getattr(dx, spec.distractor.upper(), ""))
    answer, f, v = scene.answer, {"answer_word": scene.answer.word, **scene.fields}, scene.variant
    f = {"answer_label": answer.label, **f}
    options: list[Option] = []
    for t, w in scene.shown:
        right = t is answer
        extra = {**f, "mate_word": scene.mates[t.id].word} if t.id in scene.mates else f
        options.append(
            Option(
                id=t.id,
                picture=t.picture,
                word=t.word,
                correct=right,
                feedback=fill(spec.success, answer, f) if right else fill(spec.wrong, t, extra),
                distractor="" if right else w,
            )
        )
    return Body(
        prompt=fill(_text(spec.prompt, v), answer, f),
        say=fill(_text(spec.say, v), answer, f) if spec.say else "",
        lead=[fill(line, answer, f) for line in spec.lead],
        show=fill(_text(spec.show, v), answer, f),
        options=options,
        answer=answer.id,
        read_aloud=spec.read_aloud,
        say_on_hover=spec.say_on_hover,
    )


@cache
def load() -> dict[str, PickSpec]:
    """Every spec file, by mode."""
    specs: dict[str, PickSpec] = {}
    for path in sorted(SPEC_DIR.glob("*.toml")):
        spec = PickSpec.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
        if spec.mode in specs:
            raise ValueError(f"{path.name}: the kind {spec.mode} has two spec files")
        if path.stem != spec.mode:
            raise ValueError(f"{path.name}: a spec file is named for its kind ({spec.mode}.toml)")
        specs[spec.mode] = spec
    return specs


OVERRIDES: dict[str, PickSpec] = {}  # a spec read from a path for one run (`flashtap kinds check/kit --spec`), by mode


def use_file(path: Path) -> str:
    """Take the kind's spec from `path` instead of `specs/<mode>.toml` for this process; returns the mode.

    The file is checked like any spec. It replaces an existing kind's spec only: a new kind also needs its template
    (`rounds.TEMPLATES`: version, skills, steps), which is code."""
    spec = PickSpec.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    if spec.mode not in load():
        raise ValueError(
            f"{path.name}: {spec.mode} is not a kind that is built from a spec (one of {', '.join(load())})"
        )
    OVERRIDES[spec.mode] = spec
    return spec.mode


_env_cache: tuple[str, dict[str, PickSpec]] = ("", {})


def env_files() -> list[Path]:
    """The spec files named by `FLASHTAP_SPEC_FILES` (paths separated by `os.pathsep`)."""
    return [Path(p) for p in os.environ.get("FLASHTAP_SPEC_FILES", "").split(os.pathsep) if p]


def env_specs() -> dict[str, PickSpec]:
    """The specs `FLASHTAP_SPEC_FILES` names, by mode: how a throwaway server (and the voice-sweep processes it spawns,
    which inherit the variable) draw a candidate spec's rounds for the review screenshots."""
    global _env_cache
    raw = os.environ.get("FLASHTAP_SPEC_FILES", "")
    if raw != _env_cache[0]:
        found: dict[str, PickSpec] = {}
        for path in env_files():
            spec = PickSpec.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
            if spec.mode not in load():
                raise ValueError(f"{path.name}: {spec.mode} is not a kind that is built from a spec")
            found[spec.mode] = spec
        _env_cache = (raw, found)
    return _env_cache[1]


def use_env() -> list[str]:
    """Check the variable at start (a bad path stops the server) and return the modes it replaces."""
    return list(env_specs())


@dataclass(frozen=True)
class SpecBuild:
    """A kind's body builder, which knows the spec it is made from (so a test can tell the kind uses it)."""

    mode: str

    @property
    def spec(self) -> PickSpec:
        return OVERRIDES.get(self.mode) or env_specs().get(self.mode) or load()[self.mode]

    def __call__(self, rng: random.Random, choices: int, top: int | None) -> Body:
        return build_pick(self.spec, rng, choices, top)


def builder(mode: str) -> Build:
    """The body builder for a kind described by a spec, in the form `rounds.Template` takes."""
    load()[mode]  # a kind with no spec file fails here, when rounds.py is imported
    return SpecBuild(mode)
