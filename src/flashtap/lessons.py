"""Lessons for the pack (0.106.0, docs/lessons.md): reading what `strata-agent lesson` wrote and rendering `packs/lessons-heard.toml`.

The lessons are the agent's approved output (`strata_python.lessons.Lesson` as JSON, one file each) and the spec each was written
from (`strata-agent lesson-specs`, which holds the skill's title and description). The pack keeps each lesson as that JSON text, so
a round built from it is a pure function of the pack's version, and its skills as ordinary `[[skills]]`, so the engine knows them.
"""

import json
import tomllib
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from pydantic import ValidationError

from flashtap.content.model import Pack
from flashtap.content.registry import PACKS, Registry, build, check_lessons

PACK_FILE = "lessons-heard.toml"
PACK_ID = "lessons.heard"


def _q(text: str) -> str:
    """A TOML basic string: JSON's escapes are TOML's, except that TOML also refuses U+007F unescaped."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def render_pack(
    lessons: Sequence[Mapping[str, Any]],
    specs: Mapping[str, Mapping[str, Any]],
    version: int,
    ids: Mapping[str, str],
    elsewhere: Collection[str] = (),
) -> str:
    """`packs/lessons-heard.toml`: a strand per subject, a skill per lesson skill (its title and description from the spec) and a
    `[[lessons]]` table per lesson, ordered by id so a later export differs only where a lesson did. `ids` maps a research skill id
    to Flashtap's (`curriculum/ids.toml`; a skill it lacks keeps its own id); a skill that `elsewhere` (the other packs) already
    defines is credited but not defined again."""
    out = [
        "# Lessons kept from `strata-agent lesson` (docs/lessons.md): true read-aloud texts whose rounds test the skill was learned.",
        "# `flashtap lessons import` writes it. Rounds read their lessons from here, so a round replays. Raise `version` with every",
        "# change: a round records it. `status` stays draft until a person has checked every claim against its source.",
        "",
        f"pack = {_q(PACK_ID)}",
        f"version = {version}",
        'title = "Lessons to hear"',
        'status = "draft"',
    ]
    mine = {str(x["skill"]): ids.get(str(x["skill"]), str(x["skill"])) for x in lessons}
    skills = sorted(r for r, f in mine.items() if f not in elsewhere)
    for domain in sorted({mine[s].split(".")[0] for s in skills}):
        out += [
            "",
            "[[strands]]",
            f'id = "{domain}.lessons"',
            f"domain = {_q(domain)}",
            f'title = "Lessons in {domain}"',
        ]
    for s in skills:
        spec = specs.get(s, {})
        out += ["", "[[skills]]", f"id = {_q(mine[s])}", f"title = {_q(str(spec.get('title') or s))}"]
        out += [f'strand = "{mine[s].split(".")[0]}.lessons"', f"description = {_q(str(spec.get('description', '')))}"]
    for x in sorted(lessons, key=lambda x: str(x["id"])):
        out += [
            "",
            "[[lessons]]",
            f"id = {_q(str(x['id']))}",
            f"title = {_q(str(x['title']))}",
            f"skill = {_q(mine[str(x['skill'])])}",
        ]
        out += [f"band = {_q(str(x['level']))}", f"lesson = {_q(json.dumps(x, ensure_ascii=False, sort_keys=True))}"]
    return "\n".join(out) + "\n"


def check_pack(text: str) -> list[str]:
    """What is wrong with a rendered pack, read back as the server will read it (the model, then the lesson checks). Empty when sound."""
    try:
        pack = Pack.model_validate(tomllib.loads(text))
    except (tomllib.TOMLDecodeError, ValidationError) as e:
        return [f"the pack cannot be read back: {e}"]
    registry = Registry([pack])
    registry.skills = {**dict(build(PACKS)[0].skills), **{s.id: s for s in pack.skills}}
    problems = [f"{p.where}: {p.message}" for p in check_lessons(registry)]
    return problems


def add_ids(text: str, new: Sequence[str]) -> str:
    """`curriculum/ids.toml` with each research skill id in `new` mapped to itself, at the end of the `[skills]` table (which comes
    before `[frameworks]`)."""
    head, sep, tail = text.partition("\n[frameworks]")
    if not sep:
        raise ValueError("ids.toml has no [frameworks] table")
    return head.rstrip("\n") + "\n" + "".join(f'"{k}" = "{k}"\n' for k in new) + "\n[frameworks]" + tail
