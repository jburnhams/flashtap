"""What the evidence says about a learner, for a grown-up: estimates per skill, a reporting state, and why each attempt
counted or did not. Everything here is computed from the event log on each read, never stored, so a rebuild from the
log (an export, or the database after a restore) gives the same answer; `differences` checks that.

Reporting states (spec §13) are derived labels, not the model's state: the model's state is the estimates.

- `unobserved`: no attempt has touched the skill. Kept apart from every other state: no evidence is not "not mastered".
- `introduced`: touched, but fewer than `ENOUGH` counted first answers.
- `emerging`: enough counted answers, but BKT's P(known) is below `INDEPENDENT`.
- `independent`: BKT's P(known) at least `INDEPENDENT` and the rule baseline's recent share at least `RECENT`, with
  at least `ENOUGH` right answers in rounds written to assess this skill (primary). Right answers where it was only
  secondary or a confound move the estimates but cannot make a skill independent alone: a right answer to a task that
  needs several skills is not proof of each of them (§8).
- `generalised`: independent, and its **transfer** passed (`transfer.py`): the latest two answers in its transfer kind,
  a second form of the skill held out of practice, right, beside a right answer in a practice kind. So it is not one
  game learnt by heart (§11: "strong skill in one mechanic only"; §13 "transfer probes pass"). Before 0.13.0 this was
  "right in at least two mechanics", in any role, which a right answer in a round that only needed the skill could
  meet, and which two kinds of the same mechanic (Listen and Sounds) never could.
- `retained`: generalised, right again at least `RETAINED_AFTER` after its first counted right answer, and the latest
  counted answer right.

A **suspected misconception** (`misconceptions.py`: wrong taps landing on the option it predicts more often than luck
would) holds every skill it bears on at `emerging`, whatever the estimates say: a learner who mostly reads numerals but
keeps taking 9 for 6 is not yet independent at reading them. It lifts as soon as the misconception is cleared (answered
right, with the trap on offer, a few times running). It moves no estimate: BKT already counted those answers as wrong.

**Fluency** (`fluency.py`), how quickly right first answers come, is reported beside the state and never moves it or
an estimate (§10: speed is not mastery).

A grown-up's override (`evidence.Told`) is shown beside the state (`told`) and folded into BKT's estimate at its time,
but it is not an answer: it adds no counted answers, so it cannot make a state on its own. A skill with an override and
no rounds stays `unobserved` by Flashtap, with the grown-up's word beside it.

The thresholds are experimental defaults (§13 asks for "no global accuracy threshold" in the end: P3 replaces them with
uncertainty once there is data).
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Literal, cast

from pydantic import BaseModel, Field
from strata_python.contracts import ApiModel

from flashtap import content, served
from flashtap import distractors as dx
from flashtap.content.model import Misconception
from flashtap.learners import misconceptions
from flashtap.learners.estimators import BAYES, ESTIMATORS, RULE, Estimate, model_id
from flashtap.learners.evidence import TOLD_P, Event, Told, Use, observations, standing, uses
from flashtap.learners.fluency import Fluency, fluency, starts
from flashtap.learners.transfer import Transfer, is_practice, transfer
from flashtap.mechanics import Mode, QRole

ENOUGH = 3
INDEPENDENT = 0.85
RECENT = 0.8  # 4 of the last 5
RETAINED_AFTER = timedelta(days=7)


class State(StrEnum):
    UNOBSERVED = "unobserved"
    INTRODUCED = "introduced"
    EMERGING = "emerging"
    INDEPENDENT = "independent"
    GENERALISED = "generalised"
    RETAINED = "retained"


class SkillInfo(BaseModel):
    """A skill as the packs name it."""

    id: str
    title: str
    domain: str
    strand: str


class SkillReport(ApiModel):  # every field always sent: the web app's type has no `?`
    skill: str
    title: str
    domain: str
    strand: str
    state: State
    estimates: list[Estimate]  # BKT first, then the rule; empty with no evidence (a prior is not evidence), BKT alone
    # with only a grown-up's word
    counted: int  # first answers counted for this skill
    right: int  # of which right
    held: int  # attempts that touched it but did not count (a wrong answer on a secondary skill, or held back)
    mechanics: list[str]  # the mechanics of its counted right answers
    last_seen: datetime | None  # the latest attempt that touched it
    told: Told | None = None  # the latest grown-up's override standing, if any (absent from exports before 0.8.0)
    # How quickly right first answers come (0.12.0; never part of the state), and the misconceptions suspected on it,
    # by title, which hold it at emerging. Both absent from exports before 0.12.0, whose attempts recorded no traps.
    fluency: Fluency | None = None
    suspected: list[str] = Field(default_factory=list[str])
    # Its transfer kind and how it went there (0.13.0; None for a skill no practice kind assesses, which has none).
    transfer: Transfer | None = None


class ModelInfo(BaseModel):
    model: str
    description: str


MODELS = [ModelInfo(model=model_id(e), description=e.description) for e in ESTIMATORS]


def state_of(
    counted: Sequence[Use], estimates: Mapping[str, Estimate], touched: bool, moved: Transfer | None = None
) -> State:
    """`moved`: the skill's transfer evidence (`transfer.transfer`); with none, a skill stops at independent."""
    if not touched:
        return State.UNOBSERVED
    bkt, rule = estimates.get(model_id(BAYES)), estimates.get(model_id(RULE))
    if len(counted) < ENOUGH or bkt is None or rule is None:
        return State.INTRODUCED
    rights = [u for u in counted if u.event.first_correct]
    primary = [u for u in rights if u.role == "primary"]
    if bkt.p < INDEPENDENT or rule.p < RECENT or len(primary) < ENOUGH:
        return State.EMERGING
    if moved is None or not moved.passed or not any(is_practice(u.event) for u in primary):
        return State.INDEPENDENT
    first = rights[0].event.presented_at
    if counted[-1].event.first_correct and any(u.event.presented_at - first >= RETAINED_AFTER for u in rights):
        return State.RETAINED
    return State.GENERALISED


HELD = (State.INDEPENDENT, State.GENERALISED, State.RETAINED)  # the states a suspected misconception holds back


def known_misconceptions() -> Mapping[str, Misconception]:
    return content.load().misconceptions


def skill_reports(
    events: Iterable[Event],
    skills: Sequence[SkillInfo],
    told: Iterable[Told] = (),
    catalogue: Mapping[str, Misconception] | None = None,
) -> list[SkillReport]:
    """One report per skill in `skills`, then any skill the log names that the packs no longer do (by its id).
    `told`: the learner's overrides, withdrawn ones included (they are left out here). `catalogue`: the packs'
    misconceptions (all of them by default)."""
    events = list(events)
    info = {s.id: s for s in skills}
    started = starts(events)
    held_by = misconceptions.suspected(
        misconceptions.report(events, catalogue if catalogue is not None else known_misconceptions())
    )
    by_skill = uses(events, {s.id: s.title for s in skills})
    known = [*skills, *(SkillInfo(id=k, title=k, domain="", strand="") for k in sorted(by_skill) if k not in info)]
    said: dict[str, list[Told]] = {}
    for t in standing(told):
        said.setdefault(t.skill, []).append(t)
    out: list[SkillReport] = []
    for s in known:
        all_uses = by_skill.get(s.id, [])
        live = [u for u in all_uses if u.event.struck is None and not u.event.trial]
        counted = [u for u in live if u.counted]
        obs = observations(counted)
        points = [(t.at, TOLD_P[t.says]) for t in said.get(s.id, [])]
        if counted:
            estimates = [e.estimate(obs, points) for e in ESTIMATORS]
        else:
            estimates = [BAYES.estimate(obs, points)] if points else []
        moved = transfer(s.id, counted)
        state = state_of(counted, {e.model: e for e in estimates}, bool(live), moved)
        held_back = held_by.get(s.id, [])
        if held_back and state in HELD:
            state = State.EMERGING
        out.append(
            SkillReport(
                skill=s.id,
                title=s.title,
                domain=s.domain,
                strand=s.strand,
                state=state,
                estimates=estimates,
                counted=len(counted),
                right=sum(u.event.first_correct for u in counted),
                held=len(live) - len(counted),
                mechanics=sorted({u.event.mechanic for u in counted if u.event.first_correct}),
                last_seen=max((u.event.presented_at for u in live), default=None),
                told=said[s.id][-1] if s.id in said else None,
                fluency=fluency(live, started),
                suspected=held_back,
                transfer=moved,
            )
        )
    return out


class EvidenceRow(BaseModel):
    """One attempt as it bears on one skill: the provenance behind an estimate."""

    event_id: str
    at: datetime
    mode: Mode  # typed, not str, so the web app's generated types name the kinds (web/src/api.generated.ts)
    version: int
    choices: int
    seed: int
    role: QRole
    answer: str  # the first answer in words: "9", "the duck", "an arrangement"
    correct: bool
    counted: bool
    why: str  # why it did not count; empty when it did
    struck: bool
    tries: int
    outcome: Literal["right", "missed", "left"]
    seconds: float  # from showing the round to the first answer
    mistake: str  # what a wrong first answer was, in words: a misconception's title, or the kind of option it was


# A wrong option in words, by the generator that chose it (distractors.py); a random one says nothing.
DISTRACTOR_WORDS: dict[str, str] = {
    dx.NEAR_NUMBER: "a number close to it",
    dx.REVERSAL: "the digits turned round",
    dx.CONFUSABLE_GRAPHEME: "a letter that looks like it",
    dx.PHONOLOGICAL_NEIGHBOUR: "a sound close to it",
    dx.SAME_CATEGORY: "another of the same kind",
}


def mistake(e: Event, titles: Mapping[str, str]) -> str:
    """A wrong first answer in words: the misconception it showed (by title), else the kind of wrong option; empty for
    a right one, a random one, an arrangement, or an attempt from before 0.12.0."""
    if e.first_correct:
        return ""
    m = e.showed()
    if m is not None:
        return titles.get(m, m)
    return DISTRACTOR_WORDS.get(e.distractor or "", "")


def describe(e: Event) -> str:
    """The first answer in words, from the rebuilt round; the bare id when its template version or the packs it was
    made from are no longer kept (a round rebuilt from today's words could put another word under that id)."""
    option = e.first_answer.get("option")
    if not isinstance(option, str):
        return "an arrangement"
    try:
        r = served.recall(Mode(e.mode), e.choices, e.seed, e.version, e.content or None, e.level)
    except ValueError:
        return option
    return next((o.word for o in r.options if o.id == option), option)


def evidence_rows(events: Iterable[Event], skill: str, titles: Mapping[str, str]) -> list[EvidenceRow]:
    """The attempts that touched `skill`, newest first."""
    named = {k: m.title for k, m in known_misconceptions().items()}
    rows = [
        EvidenceRow(
            event_id=u.event.event_id,
            at=u.event.presented_at,
            mode=Mode(u.event.mode),
            version=u.event.version,
            choices=u.event.choices,
            seed=u.event.seed,
            role=QRole(u.role),
            answer=describe(u.event),
            correct=u.event.first_correct,
            counted=u.counted,
            why=u.why,
            struck=u.event.struck is not None,
            tries=u.event.tries,
            outcome=cast("Literal['right', 'missed', 'left']", u.event.outcome),  # as AttemptIn took it
            seconds=round(u.event.seconds, 1),
            mistake=mistake(u.event, named),
        )
        for u in uses(events, titles).get(skill, [])
    ]
    return rows[::-1]


def differences(
    saved: Sequence[SkillReport], rebuilt: Sequence[SkillReport], absent: frozenset[str] = frozenset()
) -> list[str]:
    """Where a rebuilt report differs from a saved one, as sentences; empty when they agree exactly. `absent`: fields
    the saved report's format did not record (`store.ADDED`), which are not compared."""
    a = {r.skill: r for r in saved}
    b = {r.skill: r for r in rebuilt}
    out = [f"{k}: only in the saved report" for k in sorted(a.keys() - b.keys())]
    out += [f"{k}: only in the rebuilt report" for k in sorted(b.keys() - a.keys())]
    for k in sorted(a.keys() & b.keys()):
        x, y = a[k].model_dump(mode="json"), b[k].model_dump(mode="json")
        out += [f"{k}: {f} was {x[f]!r}, rebuilt {y[f]!r}" for f in x if f not in absent and x[f] != y[f]]
    return out
