"""How much of the research graph Flashtap has a round for, and which skills its play has adopted.

- **Coverage**: each skill of the graph is counted once, by the best round whose primary skill it is: live, then on
  trial, then a draft, then none. A skill no round can ask (`curriculum/cannot_ask.toml`: speech, handwriting, the
  learner's own writing) is counted apart, so what is left with no round is work that can be done.
- **Adopted**: a skill leaves draft in learning-research once a live round on it has been played without a stuck flag
  (its `design/flashtap-way-forward.md`, phase 7 step 9). Played means by a learner with enough first answers for the
  stuck rule to have spoken (`picker.STUCK_ANSWERS`), or one lucky tap would adopt a skill. The result is research ids
  and nothing about who played.
"""

import json
import tomllib
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from flashtap import rounds
from flashtap.content import bundle
from flashtap.learners.evidence import Event

CANNOT_ASK = bundle.BUNDLE.with_name("cannot_ask.toml")
LIVE, TRIAL, DRAFT, NONE = "live", "trial", "draft", "none"
_RANK = {NONE: 0, DRAFT: 1, TRIAL: 2, LIVE: 3}


class Reason(BaseModel):
    """One table of `cannot_ask.toml`: why, and the skills it is true of."""

    model_config = ConfigDict(extra="forbid")

    why: str
    skills: list[str]


class Row(BaseModel):
    """One subject in one band."""

    subject: str
    band: str
    skills: int = 0
    live: int = 0
    trial: int = 0
    draft: int = 0
    none: int = 0  # no round, and one could be made
    cannot_ask: int = 0
    missing: list[str] = []  # the ids counted in `none`


@cache
def cannot_ask(path: Path = CANNOT_ASK) -> dict[str, str]:
    """Each skill no round can ask, and the reason's name. A skill under two reasons, or one the graph lacks, is an
    error: the list would be counting something else than it says."""
    graph = {s.id for s in bundle.load().skills}
    out: dict[str, str] = {}
    for name, table in tomllib.loads(path.read_text(encoding="utf-8")).items():
        for skill in Reason.model_validate(table).skills:
            if skill in out:
                raise ValueError(f"{path.name}: {skill} is listed twice ({out[skill]}, {name})")
            if skill not in graph:
                raise ValueError(f"{path.name}: {skill} is not a skill of the curriculum bundle")
            out[skill] = name
    return out


def _research_ids() -> dict[str, str]:
    """Pack id -> research id, for the skills Flashtap renamed."""
    return {pack: research for research, pack in bundle.load().flashtap_ids().items()}


def best_rounds(engine: Engine | None) -> dict[str, str]:
    """The best status of a practice round for each research skill that is some round's primary. With no templates in
    the database the built-in kinds are what is played, and all of them are live."""
    from flashtap.templates.runtime import expand_candidates, load_runtime_templates

    found: defaultdict[str, str] = defaultdict(lambda: NONE)
    research = _research_ids()

    def see(skill: str, status: str) -> None:
        skill = research.get(skill, skill)
        if _RANK[status] > _RANK[found[skill]]:
            found[skill] = status

    catalog = load_runtime_templates(engine)
    for t in expand_candidates(catalog):  # a template that serves several skills asks each of them
        if t.role == "transfer":
            continue
        for skill in [t.primary_skill] if t.primary_skill else []:
            see(skill, t.status if t.status in (LIVE, TRIAL) else DRAFT)
    if not catalog:
        for t in rounds.TEMPLATES.values():
            if not t.held_out:
                see(next(s for s, role in t.skills if role == "primary"), LIVE)
    return dict(found)


def rows(best: Mapping[str, str], subjects: Iterable[str] = (), bands: Sequence[str] = ()) -> list[Row]:
    """The count by subject and band, in the graph's order. `bands` are prefixes: `L0` is the four early bands."""
    b, out, wanted = bundle.load(), dict[tuple[str, str], Row](), set(subjects)
    apart = cannot_ask()
    for s in b.skills:
        if (wanted and s.subject not in wanted) or (bands and not s.band.startswith(tuple(bands))):
            continue
        row = out.setdefault((s.subject, s.band), Row(subject=s.subject, band=s.band))
        row.skills += 1
        status = best.get(s.id, NONE)
        if status == NONE and s.id in apart:
            row.cannot_ask += 1
            continue
        if status == NONE:
            row.missing.append(s.id)
        setattr(row, status, getattr(row, status) + 1)
    order = {x.id: x.order for x in b.bands}
    return sorted(out.values(), key=lambda r: (r.subject, order[r.band]))


def lines(found: Sequence[Row]) -> list[str]:
    out = [f"{'subject':<20} {'band':<5} {'skills':>6} {LIVE:>5} {TRIAL:>5} {DRAFT:>5} {'none':>5} {'cannot ask':>10}"]
    total: Counter[str] = Counter()
    for r in found:
        cells = {k: getattr(r, k) for k in ("skills", LIVE, TRIAL, DRAFT, NONE, "cannot_ask")}
        total.update(cells)
        out.append(f"{r.subject:<20} {r.band:<5} " + _cells(cells))
    return [*out, f"{'all':<20} {'':<5} " + _cells(total)]


def as_json(found: Sequence[Row]) -> str:
    return json.dumps([r.model_dump() for r in found], indent=1)


def _cells(c: Mapping[str, int]) -> str:
    return f"{c['skills']:>6} {c[LIVE]:>5} {c[TRIAL]:>5} {c[DRAFT]:>5} {c[NONE]:>5} {c['cannot_ask']:>10}"


def adopted(db: Session) -> list[str]:
    """The research ids whose live round has been played without a stuck flag, by every learner who played it."""
    from flashtap.engine import sessions
    from flashtap.learners import store

    research, live = _research_ids(), best_rounds(sessions.engine_of(db))
    good: set[str] = set()
    bad: set[str] = set()
    for learner in store.list_learners(db):
        enough, stuck = _outcomes(store.events(db, learner.id))
        good |= enough
        bad |= stuck
    clean = {research.get(s, s) for s in good} - {research.get(s, s) for s in bad}
    return sorted(s for s in clean if live.get(s) == LIVE)


def _outcomes(log: Iterable[Event]) -> tuple[set[str], set[str]]:
    """The skills one learner has answered enough of for the stuck rule to speak, and those it called stuck. Judged by
    kind and skill together: a template that serves several skills may log them all under its one id."""
    from flashtap.engine import picker

    logs: defaultdict[tuple[str, str], list[Event]] = defaultdict(list)
    for e in log:
        for s in e.skills:
            if s.role == "primary":
                logs[e.mode, s.skill].append(e)
    enough: set[str] = set()
    stuck: set[str] = set()
    for (_, skill), events in logs.items():
        same: list[picker.Answer] = []
        for a in picker.answers(events):  # which leaves out struck answers and trials
            same.append(a)
            # Asked after every answer, as of that answer: being unstuck again later does not take the flag away.
            if picker.stuck(same, None if a.level is None else 0, a.at):
                stuck.add(skill)
        if len(same) >= picker.STUCK_ANSWERS:
            enough.add(skill)
    return enough, stuck
