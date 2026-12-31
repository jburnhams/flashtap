"""What a grown-up sees of one learner on the teacher's pages: where they are on the pathway, what they have done
lately, and an appraisal of their skills worded as what the evidence says and what to try (the owner, 2026-12-01: "a per
learner page showing their recent activity and appraisal of their skills / deficiencies").

Everything is computed from the log on each read, as the Learner screen's profile is, and from the numbers the engine
already keeps (the state and estimates of `learners/report.py`, the engine's `Knowledge` for the band reached and the
learner's confidence), so this page and the engine never count differently. Nothing here moves an estimate. Wording
follows the Learner screen's rule (spec §13): "not seen yet" is never "not mastered", a suspected mix-up is a hypothesis,
and speed is shown beside a skill and never as a judgement of it (§10).

`overlay` is the pathway from several learners' sides at once, for the picker on the pathway page.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from enum import StrEnum

from sqlalchemy.orm import Session
from strata_python.contracts import ApiModel

from flashtap import rounds
from flashtap.engine import pathway, policy
from flashtap.engine.model import SHAPE, Graph, Knowledge, fold
from flashtap.engine.replay import as_of
from flashtap.learners import store, taps
from flashtap.learners.evidence import Event, told_as_of
from flashtap.learners.misconceptions import MisconceptionReport, MisconceptionStatus
from flashtap.learners.report import ENOUGH, SkillInfo, SkillReport, State, skill_reports

RECENT_ROUNDS = 30  # attempts listed, newest first
DAYS = 14  # days of play summarised
SHOWN = 5  # strengths, working-on items and so on listed before "and n more"
MISSING_MOST = 0.4  # a skill with `ENOUGH` counted answers and less than this chance known is one they are missing
DONE = (State.INDEPENDENT, State.GENERALISED, State.RETAINED)


class Tone(StrEnum):
    STRENGTH = "strength"
    WORKING = "working"
    GAP = "gap"
    WATCH = "watch"
    NEXT = "next"


class Item(ApiModel):
    """One line of the appraisal: what, in words, and the skill and kind it concerns."""

    tone: Tone
    skill: str
    title: str
    mode: str | None  # the kind that practises it, when one does
    text: str


class Seen(ApiModel):
    """One attempt, for the recent list."""

    event_id: str
    at: datetime
    mode: str
    name: str
    level: int | None
    right: bool  # the first answer
    tries: int
    seconds: float
    struck: bool


class Day(ApiModel):
    date: str
    rounds: int
    right: int
    # Sittings that day whose answers were rushed (learners/taps.py): a fact about the sitting, never about the learner.
    rushed: int = 0


class Standing(ApiModel):
    """Where they are on the pathway and how it is going overall."""

    band: int
    band_title: str
    shown: int  # taught skills shown by success
    taught: int
    steady: str  # "steady", "slowing" or "struggling": the engine's confidence over every kind (Knowledge.struggling)
    week: int  # rounds in the last seven days
    recent_right: int  # first answers right among the last twenty
    recent_of: int


class Appraisal(ApiModel):
    learner_id: str
    nickname: str
    standing: Standing
    items: list[Item]
    recent: list[Seen]
    days: list[Day]


class Mark(ApiModel):
    skill: str
    state: State
    shown: bool


class Placed(ApiModel):
    """One learner laid over the pathway."""

    learner_id: str
    nickname: str
    band: int
    marks: list[Mark]  # only skills with evidence; a skill absent is unobserved
    steps: dict[str, int]  # the step each played kind is at now
    standing: Standing  # the same summary the learner's own page opens with, for the Learners list
    looks: int  # lines under "to look at" in their appraisal: a suspected mix-up, a skill they keep missing


class Overlay(ApiModel):
    learners: list[Placed]


def shown(k: Knowledge, skill: str) -> bool:
    """The engine's own test (`policy._shown`): rated known on evidence of its own, never on the graph's say-so."""
    return k.state(skill).seen and k.p(skill) >= policy.MASTERED


def band_of(k: Knowledge) -> int:
    return pathway.reached(lambda s: shown(k, s), policy.POLICY.version)  # the bands the engine now decides by


def _fold(db: Session, learner_id: str, g: Graph, log: Sequence[Event], at: datetime) -> Knowledge:
    return fold(as_of(list(log), at), g, told=told_as_of(store.told(db, learner_id), at))


def _skills(db: Session, learner_id: str, skills: list[SkillInfo], log: list[Event]) -> list[SkillReport]:
    return skill_reports(log, skills, store.told(db, learner_id))


def standing_of(k: Knowledge, log: Sequence[Event], now: datetime) -> Standing:
    """Where they are and how it is going: the engine's band and confidence, and the last rounds' result."""
    band = band_of(k)
    taught = sorted(policy.TAUGHT)
    played = [e for e in log if e.struck is None]
    last20 = played[-20:]
    return Standing(
        band=band,
        band_title=pathway.BANDS[band][0],
        shown=sum(shown(k, s) for s in taught),
        taught=len(taught),
        steady=("steady", "slowing", "struggling")[k.struggling()],
        week=sum(e.presented_at >= now - timedelta(days=7) for e in played),
        recent_right=sum(e.first_correct for e in last20),
        recent_of=len(last20),
    )


def overlay(db: Session, ids: Sequence[str], g: Graph, skills: list[SkillInfo]) -> Overlay:
    now = store.now()
    out: list[Placed] = []
    for lid in ids:
        row = store.learner_row(db, lid)
        log = store.events(db, lid)
        k = _fold(db, lid, g, log, now)
        reports = _skills(db, lid, skills, log)
        marks = [
            Mark(skill=r.skill, state=r.state, shown=shown(k, r.skill))
            for r in reports
            if r.state is not State.UNOBSERVED
        ]
        mixups = store.profile(db, lid, skills, log=log).misconceptions
        found = items(k, reports, mixups, {s.id: s.title for s in skills})
        out.append(
            Placed(
                learner_id=lid,
                nickname=row.nickname,
                band=band_of(k),
                marks=marks,
                steps={str(m): s.level for m, s in k.stairs.items()},
                standing=standing_of(k, log, now),
                looks=sum(i.tone in (Tone.GAP, Tone.WATCH) for i in found),
            )
        )
    return Overlay(learners=out)


def _first_mode(skill: str) -> str | None:
    for _, modes in pathway.BANDS:
        for m in modes:
            if SHAPE[m].primary == skill:
                return m.value
    return None


def _share(r: SkillReport) -> str:
    if r.counted == 0 and r.held:
        return f"{r.held} rounds touched it and none counted yet (a wrong answer is held back while a skill it needs is unseen)"
    return f"right first time {r.right} of {r.counted}"


def _speed(r: SkillReport) -> str:
    return f", typically {r.fluency.seconds:.1f} s" if r.fluency else ""


def items(
    k: Knowledge, reports: Sequence[SkillReport], mixups: Sequence[MisconceptionReport], titles: Mapping[str, str]
) -> list[Item]:
    """The appraisal's lines, strengths first and what to look at before what to try next."""
    out: list[Item] = []
    by_skill = {r.skill: r for r in reports}
    done = sorted((r for r in reports if r.state in DONE), key=lambda r: (-list(State).index(r.state), r.title))
    for r in done[:SHOWN]:
        carried = " and it carries over to a second form" if r.state in (State.GENERALISED, State.RETAINED) else ""
        out.append(
            Item(
                tone=Tone.STRENGTH,
                skill=r.skill,
                title=r.title,
                mode=_first_mode(r.skill),
                text=f"{_share(r).capitalize()}{_speed(r)}{carried}.",
            )
        )
    for r in sorted(
        (r for r in reports if r.state in (State.INTRODUCED, State.EMERGING)), key=lambda r: (-r.counted, r.title)
    )[:SHOWN]:
        held = f"; held at emerging by a suspected mix-up ({', '.join(r.suspected)})" if r.suspected else ""
        out.append(
            Item(
                tone=Tone.WORKING,
                skill=r.skill,
                title=r.title,
                mode=_first_mode(r.skill),
                text=f"{_share(r).capitalize()}{held}.",
            )
        )
    for m in mixups:
        if m.status is MisconceptionStatus.SUSPECTED:
            text = f"Suspected mix-up: {m.signs} A hypothesis from {m.wrong} wrong answers; to tell it from a slip: {m.probe}"
            out.append(Item(tone=Tone.GAP, skill=m.skills[0] if m.skills else "", title=m.title, mode=None, text=text))
    for r in reports:
        if r.counted == 0 and r.held >= ENOUGH and r.state is not State.UNOBSERVED:
            out.append(
                Item(
                    tone=Tone.GAP,
                    skill=r.skill,
                    title=r.title,
                    mode=_first_mode(r.skill),
                    text=f"{_share(r).capitalize()}. Worth looking at what it needs first, at an easier step.",
                )
            )
    for r in reports:
        p = next((e.p for e in r.estimates if e.model.startswith("bkt")), None)
        if r.counted >= ENOUGH and p is not None and p < MISSING_MOST and r.state is not State.UNOBSERVED:
            out.append(
                Item(
                    tone=Tone.GAP,
                    skill=r.skill,
                    title=r.title,
                    mode=_first_mode(r.skill),
                    text=f"Missing most: {_share(r)}. Worth an easier step or a grown-up beside them.",
                )
            )
    for r in reports:
        if r.fluency and r.fluency.trend == "slower":
            out.append(
                Item(
                    tone=Tone.WATCH,
                    skill=r.skill,
                    title=r.title,
                    mode=_first_mode(r.skill),
                    text="Getting slower against their own earlier answers on the same kind. Speed is not mastery; it may be tiredness.",
                )
            )
        if r.transfer and r.state in DONE and r.transfer.tried >= 2 and not r.transfer.passed:
            out.append(
                Item(
                    tone=Tone.WATCH,
                    skill=r.skill,
                    title=r.title,
                    mode=_first_mode(r.skill),
                    text=f"Right in practice but not yet in its second form ({r.transfer.name}: {r.transfer.right} of {r.transfer.tried}): may be the game, not the skill.",
                )
            )
    band, nxt = band_of(k), list[Item]()
    for _, modes in pathway.BANDS[: band + 1]:
        for m in modes:
            if m in rounds.DISABLED:
                continue  # no story can build it yet: it is not something the engine can offer now
            shape = SHAPE[m]
            if not shown(k, shape.primary) and all(shown(k, s) for s in policy.needs(shape, k.graph)):
                nxt.append(
                    Item(
                        tone=Tone.NEXT,
                        skill=shape.primary,
                        title=titles.get(shape.primary, shape.primary),
                        mode=m.value,
                        text="Open to them now: everything it waits on is shown."
                        if shape.primary not in by_skill or by_skill[shape.primary].state is State.UNOBSERVED
                        else "Open and being learnt.",
                    )
                )
    out.extend(nxt[:SHOWN])
    return out


def appraise(db: Session, learner_id: str, g: Graph, skills: list[SkillInfo]) -> Appraisal:
    now = store.now()
    row = store.learner_row(db, learner_id)
    log = store.events(db, learner_id)
    k = _fold(db, learner_id, g, log, now)
    reports = _skills(db, learner_id, skills, log)
    titles = {s.id: s.title for s in skills}
    mixups = store.profile(db, learner_id, skills, log=log).misconceptions
    played = [e for e in log if e.struck is None]
    days: Counter[str] = Counter()
    rights: Counter[str] = Counter()
    sittings: dict[tuple[str, str], list[tuple[dict[str, object] | None, bool]]] = {}
    for e in played:
        if e.presented_at >= now - timedelta(days=DAYS):
            days[e.presented_at.date().isoformat()] += 1
            rights[e.presented_at.date().isoformat()] += e.first_correct
            sittings.setdefault((e.presented_at.date().isoformat(), e.session_id), []).append((e.taps, e.first_correct))
    hurried = Counter(day for (day, _), answers in sittings.items() if taps.sitting_rushed(answers))
    return Appraisal(
        learner_id=learner_id,
        nickname=row.nickname,
        standing=standing_of(k, log, now),
        items=items(k, reports, mixups, titles),
        recent=[
            Seen(
                event_id=e.event_id,
                at=e.presented_at,
                mode=e.mode,
                name=_name(e.mode),
                level=e.level,
                right=e.first_correct,
                tries=e.tries,
                seconds=round(e.seconds, 1),
                struck=e.struck is not None,
            )
            for e in reversed(log[-RECENT_ROUNDS:])
        ],
        days=[Day(date=d, rounds=n, right=rights[d], rushed=hurried[d]) for d, n in sorted(days.items(), reverse=True)],
    )


def _name(mode: str) -> str:
    try:
        return rounds.MODE_NAMES[rounds.Mode(mode)][0]
    except ValueError:
        return mode
