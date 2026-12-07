"""Flashtap's pictures: a catalogue of named pictures a round can draw, picked at random by category.

A picture is a Noto colour icon (`noto:<name>`) or a Lucide line icon (`lucide:<name>`, 40 curated, ISC), drawn by
strata-react's `Picture`, with an English name, a title (singular and plural),
a category and tags. A round asks for one, so a kind picks from a category instead of a fixed list, and the same kind
can show a cat, a dog or a fox without a new template. `catalogue.json` is compiled once by `tools/build_pictures.py`
and checked in; nothing here reads the sources it was built from.

Why a catalogue and not the emoji themselves: the emoji is the glyph a font draws differently on each platform, and a
round needs a title (to say "the cat" and "the cats") and the category (to pick "another animal"). Why a title apart
from the name: the name is the picture set's label ("game die", "meat on bone"), which may have no plural or not be
what a child would call it. The title is what a round says, and its singular and plural belong together ("die", "dice").
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from functools import cache
from pathlib import Path

CATALOGUE = Path(__file__).with_name("catalogue.json")


@dataclass(frozen=True)
class Picture:
    id: str  # `set:icon`, drawn by strata-react's Picture
    emoji: str  # the glyph for a Noto picture, kept for a reader that cannot draw it; "" for a Lucide line icon
    name: str  # the picture set's label: "game die"
    title_singular: str  # what a round calls one of them: "die"
    title_plural: str  # and two or more: "dice"
    plural_checked: bool  # True once the title pair has been accepted (plurals.py)
    category: str  # "animals-nature", "food-drink", "travel-places" or "objects"
    tags: tuple[str, ...]


@cache
def catalogue() -> tuple[Picture, ...]:
    data = json.loads(CATALOGUE.read_text(encoding="utf8"))
    if data.get("version") != 2:
        raise ValueError(f"{CATALOGUE.name} is version {data.get('version')}, not 2")
    return tuple(
        Picture(
            id=p["id"],
            emoji=p["emoji"],
            name=p["name"],
            title_singular=p["title_singular"],
            title_plural=p["title_plural"],
            plural_checked=p["plural_checked"],
            category=p["category"],
            tags=tuple(p["tags"]),
        )
        for p in data["pictures"]
    )


def categories() -> tuple[str, ...]:
    return tuple(sorted({p.category for p in catalogue()}))


def pick(rng: random.Random, category: str, *, avoid: frozenset[str] = frozenset(), checked: bool = False) -> Picture:
    """A random picture from `category`, not one whose id is in `avoid` (so a round's tiles differ).

    `checked=True` keeps only pictures whose title pair has been accepted; a round that asks about two of a thing uses it.
    """
    pool = [
        p for p in catalogue() if p.category == category and p.id not in avoid and (p.plural_checked or not checked)
    ]
    if not pool:
        raise ValueError(f"no picture in {category!r} avoids {sorted(avoid)} (checked={checked})")
    return rng.choice(pool)
