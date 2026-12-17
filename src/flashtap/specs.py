"""Kinds of round described by a spec file (`src/flashtap/specs/*.toml`) instead of by a function of their own.

A spec holds what a reviewer or an editor changes: the wording (prompt, what the big picture shows, the success line and
the line for a wrong tap), the pool the answer comes from and the name of the rule that made each wrong tile. The code
holds what is logic: the pools (`POOLS`, each drawing from the seeded generator in a fixed order, so a spec makes the same
round as the function it replaced for the same seed: tests/unit/test_specs.py checks it against recorded hashes,
scripts/spec_parity.py) and the one board each `shape` makes. A new kind of pool or board is code; a new kind that uses
them is a file. `rounds.TEMPLATES` still declares the kind (version, mechanic, skills, steps) and names its builder
`specs.builder("<mode>")`.

Templates are filled in with the answer: `{word}` `{picture}` `{a}` ("a cow") `{label}` `{colour}` `{COLOUR}` (shapes only).
A wrong tile's line is filled in with that tile's own picture word. A change to a spec's wording that changes a round is
a new template version, as for any kind.
"""

import random
import tomllib
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.lexicon import Thing
from flashtap.mechanics import Option

SPEC_DIR = Path(__file__).with_name("specs")
Build = Callable[[random.Random, int, "int | None"], Body]


class PickSpec(BaseModel):
    """A one-tap round: a picture word asked for among others (shape `pick_picture`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: str
    shape: Literal["pick_picture"]
    pool: Literal["one_category", "one_of_a_colour", "all_shapes"]
    prompt: str
    show: str
    success: str
    wrong: str = "No, that's {a}."
    distractor: str

    @model_validator(mode="after")
    def _known(self) -> "PickSpec":
        if not isinstance(getattr(dx, self.distractor.upper(), None), str):
            raise ValueError(f"spec {self.mode}: {self.distractor!r} is not one of the distractor generators")
        for text in (self.prompt, self.show, self.success, self.wrong):
            try:
                fill(text, FIELDS)  # a template that names a field that does not exist fails here, not in a round
            except (KeyError, IndexError, ValueError) as e:
                raise ValueError(f"spec {self.mode}: the template {text!r} is not one the fields fill in ({e})") from e
        return self


class _Probe:
    """Stands in for a picture word to check a template names only fields there are."""

    def __getattr__(self, name: str) -> str:
        return name


FIELDS = _Probe()


def fill(template: str, t: "Thing | _Probe") -> str:
    return template.format(
        word=t.word,
        picture=t.picture,
        a=t.a,
        label=t.label,
        colour=t.colour or "",
        COLOUR=(t.colour or "").upper(),
    )


def pick(rng: random.Random, pool: tuple[Thing, ...], answer: Thing, choices: int, why: str) -> list[tuple[Thing, str]]:
    """The answer and `choices - 1` others from `pool`, shuffled; the others are named `why`. Callers pass a pool that
    holds no second right answer."""
    others = [t for t in pool if t.id != answer.id]
    shown = [(answer, ""), *((t, why) for t in rng.sample(others, min(choices - 1, len(others))))]
    rng.shuffle(shown)
    return shown


def _one_category(rng: random.Random, top: int | None, choices: int) -> tuple[tuple[Thing, ...], Thing]:
    pool = rng.choice(lexicon.words().pools(top, choices))
    return pool, rng.choice(pool)


def _one_of_a_colour(rng: random.Random, top: int | None, choices: int) -> tuple[tuple[Thing, ...], Thing]:
    shapes = lexicon.words().shapes
    answer = rng.choice(shapes)
    return tuple(t for t in shapes if t.colour != answer.colour or t is answer), answer


def _all_shapes(rng: random.Random, top: int | None, choices: int) -> tuple[tuple[Thing, ...], Thing]:
    pool = lexicon.words().shapes
    return pool, rng.choice(pool)


POOLS: dict[str, Callable[[random.Random, int | None, int], tuple[tuple[Thing, ...], Thing]]] = {
    "one_category": _one_category,
    "one_of_a_colour": _one_of_a_colour,
    "all_shapes": _all_shapes,
}


def build_pick(spec: PickSpec, rng: random.Random, choices: int, top: int | None) -> Body:
    pool, answer = POOLS[spec.pool](rng, top, choices)
    why = getattr(dx, spec.distractor.upper())
    shown = pick(rng, pool, answer, choices, why)
    return Body(
        prompt=fill(spec.prompt, answer),
        show=fill(spec.show, answer),
        options=[
            Option(
                id=t.id,
                picture=t.picture,
                word=t.word,
                correct=t is answer,
                feedback=fill(spec.success, answer) if t is answer else fill(spec.wrong, t),
                distractor="" if t is answer else w,
            )
            for t, w in shown
        ],
        answer=answer.id,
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


def builder(mode: str) -> Build:
    """The body builder for a kind described by a spec, in the form `rounds.Template` takes."""
    spec = load()[mode]
    return lambda rng, choices, top: build_pick(spec, rng, choices, top)
