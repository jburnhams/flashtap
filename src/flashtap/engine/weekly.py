"""The weekly report (learning-research `design/flashtap-way-forward.md`, "The choice" step 6 and the night job's
counts): what the night job made and what became of it, and how the picker's guesses and rules held up in play.

It is printed where Flashtap runs (`flashtap rounds report`) and never committed: it names learners by the nickname
chosen there. Everything in it is counted from what is already stored (the sets, the made rounds, the decisions the
picker logged and the answers), so a week can be printed again at any time and no table is kept for it.

What each figure is:

- **The night job**: sets made, good and failed, and the rounds wanted, made, carried over and dropped by a check
  (each set's own counts); rounds withdrawn by a review and rounds played in the week; rounds played while their
  review was still due (shown unreviewed).
- **Predicted chance against the result**: every round the picker chose whose answer is in, in bands of the chance
  it predicted: how many, the mean prediction and the share answered right first time. A band that is far off is
  the prediction to mend.
- **The day's rate**: each play day's share of right first answers for each learner against the picker's target, and
  how many days came within `NEAR` of it.
- **Stuck and known**: the share of the week's answers on a kind that was stuck when it was asked, and on one already
  known (`picker.stuck`, `picker.known`, read from the answers before it).
- **New skills**: skills a learner first answered a round of in the week.
- **The next sitting**: of the kinds a learner met again in a later session than their last, the share answered
  right first time at that first meeting: what stayed learnt between sittings.
- **On watch**: made rounds on watch that were played, the templates made live and pulled by play in the week (with
  the reason), the uses of "Not this", and the templates over three weeks on watch (`engine/watch.py`).
"""

from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import datetime, timedelta
from itertools import pairwise

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from flashtap.engine import made, madereview, picker, sessions, watch
from flashtap.learners import store
from flashtap.learners.models import Decision, MadeRound, MadeSet, utc
from flashtap.learners.store import Event

BANDS = (0.0, 0.5, 0.65, 0.8, 0.9, 1.0)  # of predicted chance; narrowest about the target, where most picks fall
NEAR = 0.1  # a day within this of the target counts as on it
DAY_FROM = 5  # first answers before a day's rate is worth reading
MAX_DAYS = 3660  # ten years: far more than there is to count, and well inside what a date can hold


class NightJob(BaseModel):
    sets_good: int = 0
    sets_failed: int = 0
    wanted: int = 0
    made: int = 0
    carried: int = 0
    dropped_by_check: int = 0
    dropped_by_review: int = 0
    played: int = 0
    shown_unreviewed: int = 0
    reviewed: dict[str, int] = Field(default_factory=dict[str, int])  # clean, minor, major in the week
    failed_reasons: list[str] = Field(default_factory=list[str])


class Band(BaseModel):
    low: float
    high: float
    n: int = 0
    predicted: float | None = None  # the mean chance predicted
    right: float | None = None  # the share answered right first time


class LearnerWeek(BaseModel):
    nickname: str
    answers: int = 0
    days: dict[str, float] = Field(default_factory=dict[str, float])  # play day -> share right, days worth reading
    days_near_target: int = 0
    on_stuck: int = 0
    on_known: int = 0
    new_skills: list[str] = Field(default_factory=list[str])
    next_sitting: int = 0  # kinds met again in a later session
    next_sitting_right: int = 0


class Weekly(BaseModel):
    since: datetime
    until: datetime
    target: float = picker.TARGET
    night: NightJob = Field(default_factory=NightJob)
    bands: list[Band] = Field(default_factory=list[Band])
    picked: int = 0  # answers to rounds the picker chose
    watch_played: int = 0
    made_live: list[str] = Field(default_factory=list[str])  # templates made live by play in the week
    pulled: dict[str, str] = Field(default_factory=dict[str, str])  # template pulled -> the reason
    not_this: int = 0  # uses of a grown-up's "Not this"
    watch_overdue: list[str] = Field(default_factory=list[str])  # over three weeks on watch, nothing decided
    learners: list[LearnerWeek] = Field(default_factory=list[LearnerWeek])
    not_built: list[str] = Field(default_factory=list[str])

    def share(self, field: str) -> float | None:
        n = sum(x.answers for x in self.learners)
        return None if not n else sum(int(getattr(x, field)) for x in self.learners) / n

    def next_sitting(self) -> float | None:
        n = sum(x.next_sitting for x in self.learners)
        return None if not n else sum(x.next_sitting_right for x in self.learners) / n


def _night(db: Session, since: datetime, until: datetime) -> NightJob:
    out = NightJob()
    for s in db.scalars(select(MadeSet).where(MadeSet.made_at >= since, MadeSet.made_at < until)):
        if s.status == made.GOOD:
            out.sets_good += 1
        else:
            out.sets_failed += 1
            if s.reason:
                out.failed_reasons.append(s.reason)
        out.wanted += s.counts.get("wanted", 0)
        out.made += s.counts.get("made", 0)
        out.carried += s.counts.get("carried", 0)
        out.dropped_by_check += s.counts.get("dropped", 0)
    read: Counter[str] = Counter()
    for (result,) in db.execute(
        select(MadeRound.review).where(MadeRound.reviewed_at >= since, MadeRound.reviewed_at < until)
    ):
        if result:
            read[result] += 1
    out.reviewed = dict(sorted(read.items()))
    out.dropped_by_review = read.get(madereview.MAJOR, 0)
    # A review is taken in only for a round still unplayed (`madereview.record`), so a round played first keeps
    # `due` for good and a past week reads the same later. The dates are compared as well, so that stays true should
    # a review ever be kept on a played round.
    for result, played_at, reviewed_at in db.execute(
        select(MadeRound.review, MadeRound.played_at, MadeRound.reviewed_at).where(
            MadeRound.played_at >= since, MadeRound.played_at < until
        )
    ):
        out.played += 1
        late = reviewed_at is not None and played_at is not None and utc(reviewed_at) > utc(played_at)
        out.shown_unreviewed += result == madereview.DUE or late
    return out


def _bands(pairs: Sequence[tuple[float, bool]]) -> list[Band]:
    out: list[Band] = []
    for low, high in pairwise(BANDS):
        # The top band takes a chance of exactly 1.
        inside = [(p, r) for p, r in pairs if low <= p < high or (high == BANDS[-1] and p == high)]
        band = Band(low=low, high=high, n=len(inside))
        if inside:
            band.predicted = sum(p for p, _ in inside) / len(inside)
            band.right = sum(r for _, r in inside) / len(inside)
        out.append(band)
    return out


def _learner(nickname: str, log: Sequence[Event], since: datetime, until: datetime) -> LearnerWeek:
    out = LearnerWeek(nickname=nickname)
    mine = [e for e in log if e.struck is None and not e.trial]
    history = picker.answers(mine)  # oldest first, as the picker reads them
    by_kind: defaultdict[str, list[picker.Answer]] = defaultdict(list)
    days: defaultdict[str, list[bool]] = defaultdict(list)
    for a in history:
        same = by_kind[a.mode]
        if since <= a.at < until:
            out.answers += 1
            days[made.day_of(a.at)].append(a.right)
            out.on_known += picker.known(same)
            out.on_stuck += picker.stuck(same, None if a.level is None else 0, a.at)
        same.append(a)
    out.days = {d: sum(rs) / len(rs) for d, rs in sorted(days.items()) if len(rs) >= DAY_FROM}
    out.days_near_target = sum(abs(r - picker.TARGET) <= NEAR for r in out.days.values())
    seen_skill: set[str] = set()
    last_session: dict[str, str] = {}
    for e in sorted(mine, key=lambda e: (utc(e.answered_at), e.event_id)):
        at = utc(e.answered_at)
        for s in e.skills:
            if s.role == "primary" and s.skill not in seen_skill:
                seen_skill.add(s.skill)
                if since <= at < until:
                    out.new_skills.append(s.skill)
        before = last_session.get(e.mode)
        if before is not None and before != e.session_id and since <= at < until:
            out.next_sitting += 1
            out.next_sitting_right += e.first_correct
        last_session[e.mode] = e.session_id
    return out


def check_days(days: int) -> None:
    """Refuse a span `report` cannot count, in words: the one place the rule is written (the command asks it before
    the database is opened)."""
    if not 1 <= days <= MAX_DAYS:
        raise ValueError(f"days must be between 1 and {MAX_DAYS}, not {days}")


def report(db: Session, now: datetime, days: int = 7) -> Weekly:
    """The report for the `days` up to `now`. `days` is held to `MAX_DAYS`: a date that far back cannot be worked out
    (an OverflowError), and nothing was made before the night job was."""
    check_days(days)
    until, since = now, now - timedelta(days=days)
    out = Weekly(since=since, until=until, night=_night(db, since, until))
    pairs: list[tuple[float, bool]] = []
    for x in store.list_learners(db):
        log = store.events(db, x.id)
        out.learners.append(_learner(x.nickname, log, since, until))
        chosen = {
            d.id: d.picker
            for d in db.scalars(
                select(Decision).where(Decision.learner_id == x.id, Decision.at >= since, Decision.picker.is_not(None))
            )
            if d.picker is not None
        }
        for e in log:
            logged = chosen.get(e.decision_id or "")
            if logged is None or e.struck is not None or not since <= utc(e.answered_at) < until:
                continue
            p = logged.get("p")
            if isinstance(p, int | float):
                pairs.append((float(p), e.first_correct))
            out.watch_played += bool(logged.get("watch"))
    out.picked, out.bands = len(pairs), _bands(pairs)
    for e in watch.events(db, since, until):
        if e.event == watch.LIVE:
            out.made_live.append(e.template_id)
        elif e.event == watch.PULLED:
            out.pulled[e.template_id] = e.reason or ""
        elif e.event == watch.NOT_THIS:
            out.not_this += 1
    out.watch_overdue = sorted(watch.overdue(db, sessions.engine_of(db), now))
    return out


def _pct(x: float | None) -> str:
    return "none" if x is None else f"{x:.0%}"


def lines(w: Weekly) -> list[str]:
    """The report as it is printed."""
    n = w.night
    out = [
        f"Flashtap, the week to {w.until.date().isoformat()} (from {w.since.date().isoformat()})",
        "",
        "The night job",
        f"  sets: {n.sets_good} good, {n.sets_failed} failed",
        f"  rounds: wanted {n.wanted}, made {n.made}, carried over {n.carried}, dropped by a check {n.dropped_by_check}",
        f"  dropped by a review {n.dropped_by_review}; played {n.played}, of them shown unreviewed {n.shown_unreviewed}",
        "  reviews back: " + (", ".join(f"{k} {v}" for k, v in n.reviewed.items()) or "none"),
        *(f"  failed: {r}" for r in n.failed_reasons),
        "",
        f"Predicted chance against the result ({w.picked} answers to rounds the picker chose)",
        *(
            f"  {b.low:.0%} to {b.high:.0%}: {b.n} answers, predicted {_pct(b.predicted)}, right {_pct(b.right)}"
            for b in w.bands
        ),
        "",
        f"The day's rate against {w.target:.0%} (days of {DAY_FROM} answers or more)",
    ]
    for x in w.learners:
        rates = ", ".join(f"{d[5:]} {r:.0%}" for d, r in x.days.items()) or "no day to read"
        out.append(f"  {x.nickname}: {rates}; {x.days_near_target} of {len(x.days)} within {NEAR:.0%}")
    out += [
        "",
        f"Share of answers on a stuck kind {_pct(w.share('on_stuck'))}, on a known kind {_pct(w.share('on_known'))}",
        f"The next sitting: {_pct(w.next_sitting())} right first time on kinds met again in a later session",
        f"Rounds on watch played: {w.watch_played}",
        f"  made live by play: {', '.join(w.made_live) or 'none'}",
        "  pulled: " + (", ".join(f"{t} ({r})" for t, r in w.pulled.items()) or "none"),
        f'  "Not this" used: {w.not_this}',
        f"  over three weeks on watch: {', '.join(w.watch_overdue) or 'none'}",
        "",
        "New skills shown",
        *(
            f"  {x.nickname}: {len(x.new_skills)}" + (f" ({', '.join(x.new_skills)})" if x.new_skills else "")
            for x in w.learners
        ),
        *(["", "Not built, so not counted", *(f"  {t}" for t in w.not_built)] if w.not_built else []),
    ]
    return out
