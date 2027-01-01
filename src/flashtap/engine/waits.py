"""What a draft on watch waits for: every skill the curriculum puts before its own, shown by this learner.

The engine's own rule (`template_policy._needs`) was written for live kinds. It reads a graph of the built-in kinds'
skills, where a skill only a template has needs nothing first, and it passes over a prerequisite no live kind teaches,
since waiting for that would close a live kind for good. A draft went through both gaps: a round choosing between two
words by their last letters reached a learner on first letters, whose letter sounds no live kind asks for. So the night
job asks this of a draft as well, over the whole curriculum.

A prerequisite with no practice template at all, live or draft, is still passed over (nobody could ever show it), but
the skills before *it* are not: the chain is followed to its end. One that only a draft teaches is waited for. That
draft goes on watch first, which is the order wanted. Live kinds are left to the engine: this is the night's, where no
logged decision has to replay.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import cache
from typing import TYPE_CHECKING

from flashtap.content import bundle
from flashtap.engine import model
from flashtap.engine.policy import MASTERED, NOT_WAITED_ON, Candidate, SetAside
from flashtap.templates.seed import pack_skill

if TYPE_CHECKING:
    from flashtap.templates.runtime import RuntimeTemplate


@cache
def _direct() -> Mapping[str, frozenset[str]]:
    """Each skill's own strong prerequisites, from the whole curriculum and the packs, in the packs' names."""
    out: dict[str, set[str]] = {s: set(p) for s, p in model.graph().direct.items()}
    for e in bundle.load().edges:
        if e.relation == "prerequisite-strong":
            out.setdefault(pack_skill(e.to), set()).add(pack_skill(e.from_))
    return {s: frozenset(p) for s, p in out.items()}


def before(skill: str) -> frozenset[str]:
    """Every skill the curriculum puts before `skill`, near or far."""
    direct = _direct()
    seen: set[str] = set()
    frontier = set(direct.get(skill, frozenset()))
    while frontier:
        seen |= frontier
        frontier = {p for q in frontier for p in direct.get(q, frozenset())} - seen
    return frozenset(seen - {skill})


def practised_by(templates: Iterable[RuntimeTemplate]) -> frozenset[str]:
    """The skills some practice template asks for, live or draft: what a learner can come to show."""
    return frozenset(t.pack_primary_skill for t in templates if t.role != "transfer" and t.status != "retired")


def unmet(tpl: RuntimeTemplate, practised: frozenset[str], shown: Callable[[str], bool]) -> list[str]:
    """The skills before `tpl`'s own that this learner has not shown."""
    need = frozenset[str]().union(*(before(s) for s in tpl.pack_skills)) - set(tpl.pack_skills) - NOT_WAITED_ON
    return sorted(s for s in need & practised if not shown(s))


def hold_back(
    cands: Sequence[Candidate], templates: Mapping[str, RuntimeTemplate], on_watch: set[str], k: model.Knowledge
) -> list[Candidate]:
    """`cands` with a draft on watch set aside as not yet while a skill before its own is not shown."""

    def shown(skill: str) -> bool:
        return k.state(skill).seen and k.p(skill) >= MASTERED

    practised = practised_by(templates.values())
    out: list[Candidate] = []
    for c in cands:
        tpl = templates.get(c.mode)
        watched = tpl is not None and tpl.id in on_watch and c.set_aside is not SetAside.NOT_YET
        if tpl is not None and watched and unmet(tpl, practised, shown):
            out.append(c.model_copy(update={"set_aside": SetAside.NOT_YET, "probability": 0.0}))
        else:
            out.append(c)
    return out
