"""The approved strata-etch picture of a listening story, shown on the easiest step in place of the speaker.

The browser asks strata-etch for the picture itself. What is kept here is only which stories have one
(`snapshots/story-pictures.txt`, written by `flashtap stories pictures`): that decides which skill a round counts
towards, so it must answer the same when a round is rebuilt to be judged, and offline. A picture shows who is in the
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

LIST = SNAPSHOTS_DIR / "story-pictures.txt"
PREFIX = "story:"
PLAIN = "language.listening.story"
PICTURED = "english.oral.listening_story_pictures"
# The skills a story kind teaches, the built-in kinds' (`PLAIN`) and the curriculum's own ids the stored templates use:
# a round of any of them that shows the picture is credited with `PICTURED`.
UNAIDED = frozenset(
    {
        PLAIN,
        "english.oral.listening_story",
        "english.comprehension.sequence",
        "english.comprehension.story_elements",
        "english.comprehension.character_feelings",
        "english.comprehension.story_problem_solution",
        "english.comprehension.story_why_how",
    }
)


@cache
def _held() -> frozenset[str]:
    return frozenset(LIST.read_text(encoding="utf-8").split())


def shown(story: str) -> str:
    """What a round shows for `story`'s picture (`story:<id>`), or "" when it has none."""
    return f"{PREFIX}{story}" if story in _held() else ""


def credited(skill: str, show: str) -> str:
    """The skill a round showing `show` is evidence of, where its kind teaches `skill`."""
    return PICTURED if skill in UNAIDED and show.startswith(PREFIX) else skill


def record(etch_url: str, stories: Iterable[str], path: Path = LIST) -> list[str]:
    """Ask strata-etch which of `stories` have an approved picture, keep their ids in `path` and return them."""
    base = etch_url.rstrip("/")
    if urllib.parse.urlsplit(base).scheme not in ("http", "https"):
        raise ValueError("The etch URL must be http or https.")
    held: list[str] = []
    for story in sorted(stories):
        query = urllib.parse.urlencode({"name": f"story {story}"})
        try:
            with urllib.request.urlopen(f"{base}/api/v1/picture/meta?{query}", timeout=30):  # noqa: S310
                held.append(story)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    path.write_text("".join(f"{story}\n" for story in held), encoding="utf-8")
    _held.cache_clear()
    return held
