"""The approved strata-etch picture of a listening story, shown on the easiest step in place of the speaker.

The pictures are copied into `snapshots/story-pictures/<story id>.svg` (`flashtap stories pictures`), so a round
draws the same offline and a picture only reaches a learner once it is committed here. A picture shows who is in the
story, where it is and how many there are, so only rounds that have a harder step without it use one, and a round
answered with it is evidence of listening with pictures, not of listening alone."""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from functools import cache
from pathlib import Path

from flashtap.snapshots import SNAPSHOTS_DIR

DIR = SNAPSHOTS_DIR / "story-pictures"
PREFIX = "story:"
PLAIN = "language.listening.story"
PICTURED = "english.oral.listening_story_pictures"


@cache
def _held() -> frozenset[str]:
    return frozenset(p.stem for p in DIR.glob("*.svg"))


def shown(story: str) -> str:
    """What a round shows for `story`'s picture (`story:<id>`), or "" when it has none."""
    return f"{PREFIX}{story}" if story in _held() else ""


def credited(skill: str, show: str) -> str:
    """The skill a round showing `show` is evidence of, where its kind teaches `skill`."""
    return PICTURED if skill == PLAIN and show.startswith(PREFIX) else skill


def fetch(etch_url: str, stories: Iterable[str], folder: Path = DIR) -> list[str]:
    """Copy each story's approved picture from strata-etch into `folder`, and return the stories that have one. A story
    whose picture is no longer approved loses its copy."""
    base = etch_url.rstrip("/")
    if urllib.parse.urlsplit(base).scheme not in ("http", "https"):
        raise ValueError("The etch URL must be http or https.")
    folder.mkdir(parents=True, exist_ok=True)
    held: list[str] = []
    for story in sorted(stories):
        query = urllib.parse.urlencode({"name": f"story {story}"})
        path = folder / f"{story}.svg"
        try:
            with urllib.request.urlopen(f"{base}/api/v1/picture?{query}", timeout=30) as resp:  # noqa: S310
                svg = resp.read()
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            path.unlink(missing_ok=True)
            continue
        if not svg.lstrip().startswith(b"<svg"):
            raise ValueError(f"strata-etch answered for {story!r} with something that is not an SVG.")
        path.write_bytes(svg)
        held.append(story)
    _held.cache_clear()
    return held
