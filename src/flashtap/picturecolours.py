"""The one colour each picture word's drawing is, as strata-etch records it, for asking a learner about real things.

Etch says what can be seen in a picture (`PictureMeta.shows`). `flashtap pictures colours` copies the colours into
`snapshots/picture-colours.json`, so a round is made the same offline and no running service can change a question. A
picture with no colour here is one of several colours, or one nobody has agreed on: it is never asked about and never
offered as a wrong answer, because "not recorded" does not mean "not red"."""

from __future__ import annotations

import json
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import cast

from strata_python.clients.etch import EtchClient, Rejected
from strata_python.files import write_json_atomic

from flashtap.snapshots import SNAPSHOTS_DIR

PATH = SNAPSHOTS_DIR / "picture-colours.json"

# Colours a learner could fairly take for each other in a drawing: an orange-brown camel, a pink-red sweet. The two are
# never on one board, so a tap on the "wrong" one is always a real mistake.
CLOSE: frozenset[frozenset[str]] = frozenset(
    frozenset(pair)
    for pair in (
        ("red", "orange"),
        ("red", "pink"),
        ("red", "brown"),
        ("orange", "yellow"),
        ("orange", "brown"),
        ("yellow", "brown"),
        ("pink", "purple"),
        ("blue", "purple"),
        ("grey", "white"),
        ("grey", "black"),
        ("grey", "blue"),
        ("grey", "brown"),
        ("black", "brown"),
    )
)

# Looked at one by one (2026-12-25): Etch's colour is the nearest of its eleven names, but a young child could fairly
# say another, or a second colour is as easy to see. Etch's record is kept as it is; the picture is only not used here.
UNFAIR: frozenset[str] = frozenset(
    {
        "noto:ant",  # dark grey: "black"
        "noto:badger",  # black and white stripes
        "noto:basket",  # straw
        "noto:butter",  # on a blue dish
        "noto:camel",  # sandy
        "noto:egg",  # as much orange as brown
        "noto:hamster",  # orange and cream
        "noto:minibus",  # white over grey, with blue windows
        "noto:parrot",  # a red head
        "noto:printer",  # blue-grey
        "noto:snail",  # pink body
        "noto:spider",  # dark grey: "black"
        "noto:spiral-shell",  # orange inside
        "noto:turkey",  # red, blue and brown
        "noto:umbrella",  # as much blue as purple
    }
)


def told_apart(a: str, b: str) -> bool:
    """Whether two colours are different enough to be on one board."""
    return a != b and frozenset((a, b)) not in CLOSE


@cache
def colours() -> dict[str, str]:
    """Picture id (`noto:frog`) to its colour, for every picture strata-etch records one for."""
    return cast("dict[str, str]", json.loads(PATH.read_text(encoding="utf-8"))["colours"])


def fair() -> dict[str, str]:
    """`colours()` without the pictures a learner could fairly call something else: the ones to ask about."""
    return {ref: colour for ref, colour in colours().items() if ref not in UNFAIR}


def fetch(client: EtchClient, pictures: Iterable[str], path: Path = PATH) -> dict[str, str]:
    """Copy the recorded colours of `pictures` from strata-etch into `path`, and return them. A picture that Etch no
    longer has, or no longer says the colour of, loses its entry. When Etch cannot be reached nothing is written."""
    found: dict[str, str] = {}
    for ref in sorted(set(pictures)):
        try:
            meta = client.source_meta(ref)
        except Rejected as e:
            if e.status != 404:
                raise
            continue
        if colour := meta.shows.get("colour"):
            found[ref] = colour
    write_json_atomic(path, {"source": "strata-etch /api/v1/sources/{ref}/meta, shows.colour", "colours": found})
    colours.cache_clear()
    return found
