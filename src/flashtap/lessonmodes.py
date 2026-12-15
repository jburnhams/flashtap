"""The names of the lesson kinds (0.106.0, docs/lessons.md): one kind of round per (round type, skill) over the lessons of
`packs/lessons-heard.toml`, so a lesson credits the skill it teaches (Flashtap's rounds credit a fixed skill each, and the
engine, the pathway and the API are keyed on the kind).

Standard library only, because `mechanics.Mode` (an enum, whose members must exist when the class is made) reads the names from
here before anything else of Flashtap can be imported. The pack file is read directly for the same reason. A lesson added to
the pack adds its four kinds, and the policy version that first offers them freezes the skills it offers (`policy.LESSON_SKILLS_AT`).
"""

import tomllib
from functools import cache
from pathlib import Path

PACK = Path(__file__).parent / "packs" / "lessons-heard.toml"

#: The round types a lesson feeds, in the order they are offered: which did the lesson say, true or not, the missing word, and
#: a claim shown by a new example (the held-out one: the same skill asked of something the lesson never said).
KINDS: tuple[str, ...] = ("detail", "truefalse", "gap", "new")


@cache
def skills() -> tuple[str, ...]:
    """The skills the pack's lessons credit, sorted, empty when the pack is missing (a broken pack is `content check`'s to name)."""
    if not PACK.exists():
        return ()
    try:
        data = tomllib.loads(PACK.read_text(encoding="utf-8"))
        return tuple(sorted({str(x["skill"]) for x in data.get("lessons", [])}))
    except (tomllib.TOMLDecodeError, KeyError):  # `content check` reports the broken pack; the kinds just do not exist
        return ()


def value(kind: str, skill: str) -> str:
    """The kind's id in a round, a request and the log: `lesson_detail_science_biology_plant_parts`."""
    return f"lesson_{kind}_{skill.replace('.', '_')}"


def members() -> list[tuple[str, str]]:
    """(`Mode` member name, value) of every lesson kind, skill by skill."""
    return [(value(k, s).upper(), value(k, s)) for s in skills() for k in KINDS]


def add_members(namespace: dict[str, object]) -> None:
    """Put the lesson kinds into an enum's class body (`mechanics.Mode`), given its `locals()`; a function, so the loop's names do
    not become members."""
    for name, val in members():
        namespace[name] = val
