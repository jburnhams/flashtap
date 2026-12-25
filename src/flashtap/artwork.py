"""The approved strata-etch artwork that templates name by kind: `picture:tadpole`, `diagram:water-cycle`,
`scene:farm-yard` (`flashtap.templates.wanted`).

As with story pictures, it is copied into `snapshots/artwork/<kind>-<name>.svg` (`flashtap templates artwork`), so a
round draws the same offline and artwork only reaches a learner once it is committed here. A board is told to draw it as
`art:<kind>-<name>`, a picture name like any other, served from `/pictures/art/`."""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from functools import cache
from pathlib import Path

from flashtap.snapshots import SNAPSHOTS_DIR

DIR = SNAPSHOTS_DIR / "artwork"
PREFIX = "art:"
KINDS = ("picture", "diagram", "scene")


@cache
def held() -> dict[str, Path]:
    """Each artwork committed here, by the ref a template writes (`scene:farm-yard`)."""
    found = {p: p.stem.partition("-") for p in sorted(DIR.glob("*.svg"))}
    return {f"{kind}:{name}": p for p, (kind, _, name) in found.items() if kind in KINDS and name}


def shown(ref: str) -> str:
    """What a board draws for `ref` (a template's `kind:name`, or a picture's bare name), or "" when it is not held."""
    if ":" not in ref:
        ref = f"picture:{ref}"
    return f"{PREFIX}{ref.replace(':', '-', 1)}" if ref in held() else ""


def fetch(etch_url: str, refs: Iterable[str], folder: Path | None = None) -> list[str]:
    """Copy the approved picture for each of `refs` from strata-etch into `folder`, and return the refs that have one.
    Anything else in the folder goes: what is no longer approved, or no longer named."""
    base = etch_url.rstrip("/")
    if urllib.parse.urlsplit(base).scheme not in ("http", "https"):
        raise ValueError("The etch URL must be http or https.")
    folder = folder or DIR
    folder.mkdir(parents=True, exist_ok=True)
    got: dict[str, bytes] = {}
    for ref in sorted(set(refs)):
        kind, _, name = ref.partition(":")
        words = name.replace("-", " ")
        query = urllib.parse.urlencode({"name": words if kind == "picture" else f"{words} {kind}"})
        try:
            with urllib.request.urlopen(f"{base}/api/v1/picture?{query}", timeout=30) as resp:  # noqa: S310
                svg = resp.read()
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            continue
        if not svg.lstrip().startswith(b"<svg"):
            raise ValueError(f"strata-etch answered for {ref!r} with something that is not an SVG.")
        got[ref] = svg
    wanted_files = {f"{ref.replace(':', '-', 1)}.svg": svg for ref, svg in got.items()}
    for old in folder.glob("*.svg"):
        if old.name not in wanted_files:
            old.unlink()
    for file, svg in wanted_files.items():
        (folder / file).write_bytes(svg)
    held.cache_clear()
    return list(got)
