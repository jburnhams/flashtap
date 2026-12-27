"""The one colour each picture word's drawing is, as strata-etch records it, for asking a learner about real things.

Etch says what can be seen in a picture (`PictureMeta.shows`). `flashtap pictures colours` copies the colours into
`snapshots/picture-colours.json`, so a round is made the same offline and no running service can change a question. A
picture with no colour here is one of several colours, or one nobody has agreed on: it is never asked about and never
offered as a wrong answer, because "not recorded" does not mean "not red"."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any, cast

from strata_python.client import Rejected as TaxonomyRejected
from strata_python.client import Unavailable as TaxonomyUnavailable
from strata_python.clients.etch import EtchClient, Rejected
from strata_python.clients.taxonomy import ColourEntry, TaxonomyClient
from strata_python.files import write_json_atomic

from flashtap import wordsource
from flashtap.pictures import library
from flashtap.snapshots import SNAPSHOTS_DIR

log = logging.getLogger(__name__)

PATH = SNAPSHOTS_DIR / "picture-colours.json"
# Picture id to the colours strata-etch can give it on request (its drawing has parts that may be repainted).
PAINTS_PATH = SNAPSHOTS_DIR / "picture-paints.json"
PAINTED = "~"  # "noto:dress~red" on a board is that picture asked for in red (`web/src/pictures.tsx`)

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


@cache
def paints() -> dict[str, list[str]]:
    """Picture id to the colours strata-etch says it can be painted."""
    return cast("dict[str, list[str]]", json.loads(PAINTS_PATH.read_text(encoding="utf-8"))["paints"])


def _canonical_path() -> Path:
    from flashtap import settings

    return Path(settings.SETTINGS.home()) / "wordlists" / "colours.json"


@cache
def kept_canonical() -> tuple[str, ...]:
    """Canonical colour names last fetched from `strata-taxonomy` `GET /api/v1/colours`."""
    path = _canonical_path()
    if not wordsource.enabled() or not path.is_file():
        return ()
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            items = cast("list[Any]", raw)
            return tuple(
                sorted(
                    {
                        str(entry["name"])
                        for x in items
                        if isinstance(x, dict) and (entry := cast("dict[str, Any]", x)).get("name")
                    }
                )
            )
    except (ValueError, TypeError, KeyError):
        log.warning("The kept canonical colours at %s cannot be read; ignoring them.", path)
    return ()


def fetch_canonical(client: TaxonomyClient) -> tuple[ColourEntry, ...]:
    """Read canonical colour definitions directly from `strata-taxonomy`."""
    return client.colours()


def _canonical_payload(entries: tuple[ColourEntry, ...]) -> list[dict[str, object]]:
    return [
        {"name": e.name, "hex": e.hex, "aliases": list(e.aliases), "basic": e.basic}
        for e in sorted(entries, key=lambda entry: entry.name)
    ]


def refresh_canonical(client: TaxonomyClient | None = None) -> bool:
    """Persist canonical colours from `strata-taxonomy` when live mode is enabled."""
    if not wordsource.enabled():
        return False
    try:
        entries = fetch_canonical(client or TaxonomyClient(app="flashtap"))
    except (TaxonomyRejected, TaxonomyUnavailable) as e:
        log.warning("strata-taxonomy did not give canonical colours, so the ones held are kept: %s", e)
        return False
    if not entries:
        return False
    payload = _canonical_payload(entries)
    path = _canonical_path()
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            existing = None
        if existing == payload:
            return False
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, payload)
    kept_canonical.cache_clear()
    askable.cache_clear()
    return True


@cache
def askable() -> tuple[str, ...]:
    """The colour names a learner is asked about (live from `strata-taxonomy` when available)."""
    live = kept_canonical()
    if live:
        return live
    return tuple(sorted({name for pair in CLOSE for name in pair} | set(colours().values())))


def fetch_paints(url: str, pictures: Iterable[str], path: Path = PAINTS_PATH) -> dict[str, list[str]]:
    """Ask strata-etch for each picture in each colour, exactly as a browser will, and keep the ones it answers. A
    painted round has no bundled file to fall back to, so only an answer seen here is ever asked for."""
    if not url.startswith(("http://", "https://")):
        raise ValueError("strata-etch's address must start with http:// or https://.")
    held = library.pictures()
    found: dict[str, list[str]] = {}
    for ref in sorted(set(pictures) & held.keys()):
        for colour in askable():
            query = [("look", "child-vivid"), ("fallback", ref.split(":")[0])]
            query += [("tag", tag) for tag in held[ref].tags] + [("colour", colour)]
            address = (
                f"{url.rstrip('/')}/api/v1/concepts/{held[ref].concept_id}/picture?{urllib.parse.urlencode(query)}"
            )
            try:
                with urllib.request.urlopen(address, timeout=30):  # noqa: S310 - the scheme is checked above
                    found.setdefault(ref, []).append(colour)
            except urllib.error.HTTPError as e:
                if e.code not in (400, 404):
                    raise
    write_json_atomic(path, {"source": "strata-etch /api/v1/concepts/{id}/picture?colour=", "paints": found})
    paints.cache_clear()
    return found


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
    askable.cache_clear()
    return found
