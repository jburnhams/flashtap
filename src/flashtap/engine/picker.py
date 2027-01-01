"""Flashtap's own picker: which of the rounds made overnight a learner plays next (`docs/night-job.md`).

The night job (`made.py`) leaves each learner a set of rounds, built and checked. While a set has rounds the picker
only chooses among them, so nothing new is made up while a learner waits: the chosen round is still built again from
its stored seed, once to check it is as it was made and once to serve it (`sessions._picked`). The engine (`policy.decide`) still says when a
session breaks, ends or offers a choice of two; where it would play a round, the picker's round is played instead.

Two numbers, both plain enough to read off a log:

- **The predicted chance of a right first answer** for one made round (`predicted`): the learner's first answers on
  that kind, the latest counting most and those at another step half, pulled towards a starting guess while there
  are few. The guess is the engine's chance from the night the round was made (corrected by recent form where a
  correction is kept, `correction.py`), averaged with how every learner has done on that kind and step once there are
  enough answers, and never under a lucky tap. It then moves for a step above or below the one last played and for
  days since the kind was seen.
- **The score** of each candidate (`score`), a weighted sum of factors, none of which decides alone: learning value,
  the day's running share of right first answers against a target, the area's share of the day, variety, and an
  easier round after a miss. The picker draws among the best few.

A rushed wrong answer (`learners/taps.py`) counts for less than a considered one in both, or guessing would read as
"too hard" and be answered with easier rounds. The first question after two hours away is a gentle one. A kind that
is stuck (many answers at its lowest step, no better than chance) is left out for a week. A round is shown once; a
day that plays the whole set goes round again, least recently played first.

Every choice is logged on its decision (`Decision.picker`): the set and round, the predicted chance, the day's rate,
each factor's part, and every other candidate with its chance and score.
"""

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Integer, func, select
from sqlalchemy.orm import Session

from flashtap.engine import correction, made, madereview, marks
from flashtap.learners import taps
from flashtap.learners.evidence import rushed_miss
from flashtap.learners.models import Attempt, Decision, MadeRound, Tombstone, utc
from flashtap.learners.store import Event
from flashtap.settings import PICKER_WEIGHTS

# 6 (0.151.0): rounds made to open with are kept for it.
# 5 (0.145.0): a miss is followed at once by another round of the same kind and step (`follows`).
# 4 (0.141.0): a round waiting for its review is kept back.
# 3 (0.133.0): a missed round comes back, a round seen before counts for less, one session a day.
POLICY = "picker@6"
TARGET = 0.75  # the share of right first answers a day should come to
RUSHED_WEIGHT = taps.RUSHED_WEIGHT  # what a rushed miss counts for, beside a considered answer's 1
DECAY = 0.7  # each answer back counts this much of the one after it
OTHER_STEP = 0.5  # what an answer at another step of the kind counts for
PRIOR = 3.0  # answers' worth of the starting guess
STEP = 0.1  # the chance moved for each step above or below the one last played
PER_DAY = 0.01  # and lost for each day since the kind was seen
MOST_LOST = 0.1
RECORD_FROM = 20  # first answers across all play before a kind's record joins the guess
GAP = timedelta(hours=2)  # away this long, the next question is a gentle one
BEST = 3  # the draw is among this many
LATELY = 3  # not the same kind within this many rounds
DAY_SHARE = 0.08  # no kind over this share of the day
DAY_SHARE_FROM = 12  # once the day has this many rounds, or the first few would each be over it
KNOWN_ANSWERS = 5  # a kind is known with this many answers
KNOWN_RATE = 0.8  # and this share of them right, the latest counting most
STUCK_ANSWERS = 12
STUCK_OVER = timedelta(days=14)
STUCK_FOR = timedelta(days=7)
APART = 5  # a negative round is not within this many rounds of another
AGAIN_AFTER = 5  # a round answered in the last five is not shown when the set goes round
BACK_AFTER = 5  # a missed round comes back once this many other rounds have been answered
REPEAT_WEIGHT = 0.5  # what an answer to a round seen before counts for: the right tile was shown the first time
FACTORS = ("learning", "rate", "area", "variety", "miss")
DEFAULT_WEIGHTS = PICKER_WEIGHTS  # one list, kept with the setting
LOGGED_IN_FULL = 10  # candidates whose factors are logged; the rest keep their chance and score


def parse_weights(text: str) -> dict[str, float]:
    """`learning=1,rate=1,...` as the weight of each factor. One not named keeps its default."""
    out = _pairs(DEFAULT_WEIGHTS)
    out.update(_pairs(text))
    return out


def _pairs(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        name, sep, value = part.partition("=")
        name = name.strip()
        if not sep or name not in FACTORS:
            raise ValueError(f"A weight is written factor=number, with a factor from {', '.join(FACTORS)}: {part!r}.")
        try:
            weight = float(value)
        except ValueError:
            raise ValueError(f"The weight of {name} must be a number, not {value.strip()!r}.") from None
        if not math.isfinite(weight) or weight < 0:
            raise ValueError(f"The weight of {name} must be 0 or more, not {value.strip()!r}.")
        out[name] = weight
    return out


@dataclass(frozen=True)
class Answer:
    """A first answer as the picker reads it."""

    mode: str
    level: int | None
    right: bool
    at: datetime
    weight: float  # 1, less for a rushed miss (`RUSHED_WEIGHT`) or a round seen before (`REPEAT_WEIGHT`)
    area: str
    options: int
    negative: bool = False  # it asked a negative question (`marks.negative`)
    rushed: bool = False  # a rushed miss, which says more about pace than about the round


@dataclass(frozen=True)
class Shown:
    """One showing of a made round to a learner, as its decision's log has it."""

    decision: str
    made: str
    repeat: bool  # the round had been shown before: it came back after a miss, or the set had gone round


def shown(db: Session, learner_id: str) -> list[Shown]:
    """Every made round the picker has shown `learner_id`, oldest first. Whoever counts first answers towards making
    a template live or pulling it leaves out the answers to a `repeat` (`first_showings`)."""
    log = Decision.picker
    # Only the three values: a log also holds every candidate weighed, which is not wanted for each past decision.
    rows = db.execute(
        select(
            Decision.id,
            log["made"].as_string(),
            log["again"].as_boolean(),
            log["back"].as_boolean(),
            log["unseen"].as_boolean(),
        )
        .where(Decision.learner_id == learner_id, Decision.policy.like("picker@%"))
        .order_by(Decision.at, Decision.id)
    ).all()
    # `unseen`: made ahead and put back before any page had it (`held.resume`), so it showed nothing.
    return [
        Shown(id_, made_id, bool(again or back)) for id_, made_id, again, back, unseen in rows if made_id and not unseen
    ]


def first_showings(showings: Sequence[Shown]) -> frozenset[str]:
    """The decisions that showed a made round for the first time."""
    return frozenset(s.decision for s in showings if not s.repeat)


def due_back(log: Sequence[Event], showings: Sequence[Shown], now: datetime) -> list[str]:
    """The made rounds due to come back: missed today on their first showing with no second try given, not yet back,
    and with `BACK_AFTER` other rounds answered since. Oldest miss first."""
    by_decision = {s.decision: s for s in showings}
    back = {s.made for s in showings if s.repeat}
    today = made.day_of(now)
    events = sorted((e for e in log if e.struck is None), key=lambda e: utc(e.answered_at))
    out: list[str] = []
    for i, e in enumerate(events):
        s = by_decision.get(e.decision_id or "")
        if s is None or s.repeat or s.made in back or s.made in out:
            continue
        # One try and a miss: the round gave no second go. With a second try the right tile was reached or shown.
        if e.outcome != "missed" or e.tries != 1 or made.day_of(utc(e.answered_at)) != today:
            continue
        if len(events) - i - 1 >= BACK_AFTER:
            out.append(s.made)
    return out


def answers(
    log: Sequence[Event],
    negative: frozenset[tuple[str, int | None]] = frozenset(),
    repeats: frozenset[str] = frozenset(),
) -> list[Answer]:
    """The learner's first answers, oldest first. Struck-out answers and canary trials are no evidence of theirs.
    `negative` names the (kind, step) pairs of template rounds that ask a negative question; a built-in kind that
    does is known by its name. `repeats` names the decisions that showed a round seen before, whose answers count
    for less."""
    out = [
        Answer(
            mode=e.mode,
            level=e.level,
            right=e.first_correct,
            at=utc(e.answered_at),
            weight=(RUSHED_WEIGHT if rushed_miss(e) else 1.0) * (REPEAT_WEIGHT if e.decision_id in repeats else 1.0),
            area=made.area_of(next((s.skill for s in e.skills if s.role == "primary"), "")),
            options=e.options,
            rushed=rushed_miss(e),
            negative=(e.mode, e.level) in negative or marks.negative(e.mode, e.level),
        )
        for e in log
        if e.struck is None and not e.trial
    ]
    return sorted(out, key=lambda a: a.at)


def recent(same: Sequence[Answer], level: int | None = None) -> tuple[float, float]:
    """The weighted count of `same` (one kind's answers, oldest first) and how many of them were right, the latest
    counting most and, given a step, those at another step half."""
    n = s = 0.0
    w = 1.0
    for a in reversed(same):
        ww = w * a.weight * (1.0 if level is None or a.level == level else OTHER_STEP)
        n += ww
        s += ww * a.right
        w *= DECAY
    return n, s


def guess(p_right: float, record: tuple[int, int] | None, tiles: int) -> float:
    """The starting guess: the chance worked out when the round was made, with the kind's record across all play
    once that is long enough, and never under a lucky tap."""
    p = p_right
    if record is not None and record[0] >= RECORD_FROM:
        p = (p + record[1] / record[0]) / 2
    return max(p, 1 / tiles if tiles > 0 else 0.0)


def predicted(start: float, level: int | None, same: Sequence[Answer], now: datetime) -> float:
    """The chance of a right first answer on a round of a kind at `level`, from the starting guess `start` and the
    learner's answers on the kind (`same`, oldest first)."""
    n, s = recent(same, level)
    p = (s + PRIOR * start) / (n + PRIOR)
    if same:
        last = same[-1]
        if level is not None and last.level is not None:
            p -= STEP * (level - last.level)
        p -= min(MOST_LOST, PER_DAY * max(0, (now - last.at).days))
    return min(max(p, 0.02), 0.98)


def known(same: Sequence[Answer]) -> bool:
    n, s = recent(same)
    return len(same) >= KNOWN_ANSWERS and s / n >= KNOWN_RATE


def stuck(same: Sequence[Answer], lowest: int | None, now: datetime) -> bool:
    """Whether a kind is stuck: some answer of the last week was the latest of `STUCK_ANSWERS` or more first answers
    at its lowest step in the fortnight up to it, with the share right not clearly above a lucky tap for its tiles
    (two standard errors). It is then left out for a week from that answer, since more of the same round is not
    teaching. The fortnight is counted back from the answer, not from now, or the week would end early as the first
    of the twelve grew old."""
    low = [a for a in same if a.level == lowest and a.options > 1]
    for i in range(len(low) - 1, -1, -1):
        last = low[i]
        if now - last.at > STUCK_FOR:
            break
        seen = [a for a in low[: i + 1] if last.at - a.at <= STUCK_OVER]
        if len(seen) < STUCK_ANSWERS:
            continue
        chance = sum(1 / a.options for a in seen) / len(seen)
        if sum(a.right for a in seen) / len(seen) <= chance + 2 * math.sqrt(chance * (1 - chance) / len(seen)):
            return True
    return False


@dataclass(frozen=True)
class Day:
    """The play day so far (`made.day_of`), as the factors read it."""

    n: float = 0.0  # weighted first answers
    right: float = 0.0
    modes: tuple[str, ...] = ()  # the kind of each round answered, in order
    areas: tuple[str, ...] = ()
    missed_last: bool = False  # the last answer was a considered miss

    @property
    def rate(self) -> float | None:
        return self.right / self.n if self.n else None


def day(history: Sequence[Answer], now: datetime) -> Day:
    today = [a for a in history if made.day_of(a.at) == made.day_of(now)]
    return Day(
        n=sum(a.weight for a in today),
        right=sum(a.weight * a.right for a in today),
        modes=tuple(a.mode for a in today),
        areas=tuple(a.area for a in today),
        missed_last=bool(today) and not today[-1].right and not today[-1].rushed,
    )


def away(history: Sequence[Answer], now: datetime) -> bool:
    """Whether the next question opens a sitting: nothing answered in the last two hours."""
    return not history or now - history[-1].at >= GAP


def follows(history: Sequence[Answer], now: datetime) -> tuple[str, int | None] | None:
    """The kind and step the next round should be of because the last answer missed one: a new question of the same
    kind and step straight after a miss, so what the lit tile just showed is used at once and a guess earns no change
    of subject. None when the last answer was right, was before this sitting, or asked a negative question (a negative
    round never follows a miss), and after a follow-up that was missed too: one follow-up to a miss, so a learner who
    cannot do the kind yet is not kept on it."""
    if not history or history[-1].right or history[-1].negative or now - history[-1].at >= GAP:
        return None
    last = history[-1]
    before = history[-2] if len(history) > 1 else None
    if (
        before is not None
        and not before.right
        and (before.mode, before.level) == (last.mode, last.level)
        and last.at - before.at < GAP  # a miss at the end of an earlier sitting was followed by nothing
    ):
        return None
    return last.mode, last.level


@dataclass(frozen=True)
class Scored:
    id: str  # the made round
    mode: str
    level: int | None
    area: str
    p: float
    known: bool
    factors: Mapping[str, float]  # each factor, before its weight
    score: float
    watch: bool = False
    negative: bool = False
    kept: bool = False  # made to open a sitting with (`MadeRound.opener`)
    waiting: bool = False  # drawn for the agent review, which has not come back (`madereview.DUE`)


def score(
    row: MadeRound,
    p: float,
    same: Sequence[Answer],
    today: Day,
    shares: Mapping[str, float],
    weights: Mapping[str, float],
    now: datetime,
    counts: float = 1.0,
) -> Scored:
    """One candidate's factors, each between -1 and 1, and their weighted sum. `counts` is what its answer will count
    for in the day's rate: less for a round seen before, so a different chance brings the day to the target."""
    if not same:
        learning = 1.0  # new: the night job made it only with its prerequisites shown
    elif not known(same):
        learning = 0.7
    else:  # known: worth a look again once it has been away a day
        learning = 0.4 if now - same[-1].at >= timedelta(days=1) else 0.1
    # The chance that would bring the day's share to the target if this round were the next one.
    wanted = min(max((TARGET * (today.n + counts) - today.right) / counts, 0.0), 1.0)
    total = sum(shares.values())
    due = shares.get(row.area, 0.0) / total if total else 0.0
    had = today.areas.count(row.area) / len(today.areas) if today.areas else 0.0
    repeat = row.mode in today.modes[-LATELY:]
    many = len(today.modes) >= DAY_SHARE_FROM and today.modes.count(row.mode) / len(today.modes) > DAY_SHARE
    factors = {
        "learning": learning,
        "rate": 1 - 2 * abs(p - wanted),
        "area": due - had,
        "variety": -1.0 if repeat or many else 0.0,
        "miss": 2 * p - 1 if today.missed_last else 0.0,  # after a miss an easier round, so two do not follow
    }
    return Scored(
        id=row.id,
        mode=row.mode,
        level=row.level,
        area=row.area,
        p=p,
        known=known(same),
        factors=factors,
        score=sum(weights.get(k, 0.0) * v for k, v in factors.items()),
        watch=bool(row.watch),
        negative=bool(row.negative),
        kept=bool(row.opener),
        # A quick rebuild's round may be played before its review (the plan's one exception), and is marked so.
        waiting=row.review == madereview.DUE and not row.quick,
    )


@dataclass(frozen=True)
class Picked:
    row: MadeRound
    p: float
    probability: float  # of this round among those drawn from
    opener: bool  # the gentle first question after time away
    again: bool  # the set had been played through: a round seen before
    back: bool  # missed earlier today with no second try, and back for one more go
    follow: bool  # of the kind and step just missed, straight after the miss (`follows`)
    log: dict[str, Any]  # what `Decision.picker` keeps


def records(db: Session, keys: set[tuple[str, int | None]]) -> dict[tuple[str, int | None], tuple[int, int]]:
    """For each (kind, step), the first answers across every learner's play and how many were right."""
    if not keys:
        return {}
    rows = db.execute(
        select(Attempt.mode, Attempt.level, func.count(), func.sum(Attempt.first_correct.cast(Integer)))
        .outerjoin(Tombstone, Tombstone.event_id == Attempt.event_id)
        .where(Attempt.mode.in_({m for m, _ in keys}), Tombstone.event_id.is_(None), Attempt.trial.is_not(True))
        .group_by(Attempt.mode, Attempt.level)
    ).all()
    return {(m, lv): (int(n), int(r or 0)) for m, lv, n, r in rows if (m, lv) in keys}


def _tiles(payload: Mapping[str, Any]) -> int:
    r: Any = payload.get("round") or payload.get("template_round") or {}
    options: Any = r.get("options")
    return len(options) if isinstance(options, list) else 0  # pyright: ignore[reportUnknownArgumentType]


def choose(
    rows: Sequence[MadeRound],
    history: Sequence[Answer],
    now: datetime,
    key: str,
    *,
    shares: Mapping[str, float],
    weights: Mapping[str, float],
    record: Mapping[tuple[str, int | None], tuple[int, int]] | None = None,
    form: tuple[correction.Correction, Mapping[str, Sequence[bool]], Sequence[bool]] | None = None,
    again: bool = False,
    back: frozenset[str] = frozenset(),
    hold: bool = False,
) -> tuple[Scored, float, bool, list[Scored]] | None:
    """The round to play among `rows`, as (the pick, its chance of being drawn, whether it is a gentle opener, every
    candidate scored, best first); None when no round may be played. `key` seeds the draw, so a choice can be made
    again from its log. With `again` the set has been played through and `rows` are in the order to go round in: the
    first that may be played is the pick, by its place and not as a gentle opener. `back` names the rows that have
    come back after a miss. With `hold` a round still waiting for its review is no candidate at all: `pick` asks
    without it only once neither a new round nor one seen before may be played.
    The gentle opener is by time away alone, not by where a sitting starts: a sitting within two hours of the last
    answer carries on the day's session, so the gentle question comes once or twice a day and not at every break. A
    round made ahead for the next sitting cannot know how long the learner will be away; `held.resume` makes it again
    when it turns out to open a session."""
    by_mode: dict[str, list[Answer]] = {}
    for a in history:
        by_mode.setdefault(a.mode, []).append(a)
    today = day(history, now)
    scored: list[Scored] = []
    for r in rows:
        same = by_mode.get(r.mode, [])
        # A kind's steps count from 0, so that is its lowest whatever rounds of it are left in the set.
        if stuck(same, None if r.level is None else 0, now):
            continue
        start = r.p_right
        if form is not None:
            start = form[0].predict(start, form[1].get(r.mode, []), form[2])
        start = guess(start, (record or {}).get((r.mode, r.level)), _tiles(r.payload))
        counts = REPEAT_WEIGHT if again or r.id in back else 1.0
        scored.append(score(r, predicted(start, r.level, same, now), same, today, shares, weights, now, counts))
    if not scored:
        return None
    first = away(history, now)
    opener = not again and first
    # Negative rounds are kept apart: not within five rounds of another, and not straight after a miss. And neither
    # a negative round nor one on watch is ever the first question. Each rule gives way only when it would leave
    # nothing to play, since nothing is built during play.
    crowded = any(a.negative for a in history[-APART:]) or (bool(history) and not history[-1].right)
    # A round drawn for the agent review waits for it (the plan, night job step 8), while a reviewer is at work
    # (`hold`): with none, a night's reviews never come and the rounds would wait for ever.
    ready = [s for s in scored if not (hold and s.waiting)]
    if not ready:
        return None
    may = [s for s in ready if not (s.negative and (crowded or first)) and not (s.watch and first)]
    may = may or [s for s in ready if not (s.negative and crowded)] or ready
    if not first and not again:
        # A round made to open with is left for that while anything else may be played for the first time. It is still
        # played before the set goes round again.
        may = [s for s in may if not s.kept] or may
    # Straight after a miss, another round of the same kind and step when the set has one that may be played.
    after = follows(history, now)
    same_again = [s for s in may if (s.mode, s.level) == after and not s.negative] if after else []
    if again:
        ranked = same_again or may  # in the order given: least recently played first
    elif same_again:
        ranked = sorted(same_again, key=lambda s: (-s.score, s.id))
    elif opener:
        # One made to open with, else a high chance on a kind the learner knows, else the highest chance of any.
        pool = [s for s in may if s.kept] or [s for s in may if s.known] or may
        ranked = sorted(pool, key=lambda s: (-s.p, s.id))
    else:
        ranked = sorted(may, key=lambda s: (-s.score, s.id))
    best = ranked[: 1 if again else BEST]  # going round again is by order played, not a draw
    pick = random.Random(f"{key}:pick").choice(best)  # noqa: S311 - a draw among rounds, nothing secret
    rest = sorted(scored, key=lambda s: (-s.score, s.id))
    return pick, 1 / len(best), opener, rest


def pick(
    db: Session,
    learner_id: str,
    log: Sequence[Event],
    now: datetime,
    key: str,
    *,
    shares: Mapping[str, float],
    weights: Mapping[str, float],
    form: tuple[correction.Correction, Mapping[str, Sequence[bool]], Sequence[bool]] | None = None,
    skip: frozenset[str] = frozenset(),
    record: Mapping[tuple[str, int | None], tuple[int, int]] | None = None,
    showings: Sequence[Shown] | None = None,
) -> Picked | None:
    """The made round `learner_id` plays next, or None when they have no good set (the engine then carries on) or
    nothing in it may be played. `skip` names made rounds already found not to build as they were made."""
    current = made.current(db, learner_id)
    if current is None:
        return None
    # A template round that asked a negative question is known by the mark its made round carried.
    asked = db.execute(
        select(MadeRound.mode, MadeRound.level)
        .where(MadeRound.learner_id == learner_id, MadeRound.negative.is_(True))
        .distinct()
    ).all()
    showings = shown(db, learner_id) if showings is None else showings
    history = answers(log, frozenset((m, lv) for m, lv in asked), frozenset(s.decision for s in showings if s.repeat))
    rows = [r for r in made.rounds_of(db, current.id, made.UNPLAYED) if r.id not in skip]
    # A round missed earlier today with no second try is a candidate once more, beside the unplayed ones.
    due = set(due_back(log, showings, now)) - skip
    rows += [r for r in made.rounds_of(db, current.id, made.PLAYED) if r.id in due] if due else []
    record = records(db, {(r.mode, r.level) for r in made.rounds_of(db, current.id)}) if record is None else record
    hold = madereview.at_work(db, now)

    def among(rows: Sequence[MadeRound], again: bool, hold: bool) -> tuple[Scored, float, bool, list[Scored]] | None:
        return choose(
            rows,
            history,
            now,
            key,
            shares=shares,
            weights=weights,
            record=record,
            form=form,
            again=again,
            back=frozenset(due),
            hold=hold,
        )

    fresh = rows
    seen: list[MadeRound] | None = None  # read only when no new round may be played: most picks never need it

    def seen_before() -> list[MadeRound]:
        rows = sorted(
            (r for r in made.rounds_of(db, current.id, made.PLAYED) if r.id not in skip and r.played_at is not None),
            key=lambda r: (utc(r.played_at) if r.played_at is not None else now, r.id),
        )
        return rows[: max(0, len(rows) - AGAIN_AFTER)]

    again, found = False, None
    # With a reviewer at work a round waiting for its review is tried last: after the new rounds and after the set
    # going round, since a round seen before has at least been reviewed or played. It is still shown before nothing,
    # because nothing is built during play; the weekly report counts it (`weekly.shown_unreviewed`).
    for keep_back in (True, False) if hold else (False,):
        again, rows = False, fresh
        found = among(rows, again, keep_back) if rows else None
        if found is None:
            # Nothing may be played for the first time or as a round due back (none left, or their kinds are stuck):
            # the set goes round, least recently played first, leaving out the last few shown.
            seen = seen_before() if seen is None else seen
            again, rows = True, seen
            found = among(rows, again, keep_back)
        if found is not None:
            break
    if found is None:
        return None
    chosen, probability, opener, scored = found
    today = day(history, now)
    row = next(r for r in rows if r.id == chosen.id)
    follow = not again and not row.negative and follows(history, now) == (row.mode, row.level)
    return Picked(
        row=row,
        p=chosen.p,
        probability=probability,
        opener=opener,
        again=again,
        back=not again and row.id in due,
        follow=follow,
        log={
            "set": current.id,
            "made": row.id,
            "p": round(chosen.p, 4),
            "day_rate": None if today.rate is None else round(today.rate, 4),
            "day_answers": round(today.n, 2),
            "opener": opener,
            "again": again,
            "back": not again and row.id in due,
            "follow": follow,
            # When the round was last shown, if it was: a round made ahead and never loaded is put back as it was
            # (`held.resume`).
            "before": None if row.played_at is None else utc(row.played_at).isoformat(),
            "watch": chosen.watch,
            "negative": chosen.negative,
            "kept": chosen.kept,  # made to open a sitting with, whether or not it opened one
            # Shown while its review was still due, and whether rounds were being kept back for theirs.
            "waiting": chosen.waiting,
            "hold": hold,
            # The new rounds still waiting for their review when a reviewed round seen before was played in their
            # place: the candidates below are then the rounds seen before, and without this the log could not tell
            # it from a set with none left. One of a stuck kind is listed too, though its kind kept it out first.
            **(
                {"held": [r.id for r in fresh if r.review == madereview.DUE and not r.quick]}
                if hold and again and not chosen.waiting
                else {}
            ),
            "weights": dict(weights),
            "factors": {k: round(v, 4) for k, v in chosen.factors.items()},
            "score": round(chosen.score, 4),
            # Every candidate weighed: with the record of what had been played this recovers what could have been
            # chosen. Factors for the best few only, to keep a decision's row small.
            "candidates": [
                {
                    "made": s.id,
                    "mode": s.mode,
                    "level": s.level,
                    "p": round(s.p, 4),
                    "score": round(s.score, 4),
                    **({"watch": True} if s.watch else {}),
                    **({"negative": True} if s.negative else {}),
                    **({"kept": True} if s.kept else {}),
                    **({"waiting": True} if s.waiting else {}),
                    **({"factors": {k: round(v, 4) for k, v in s.factors.items()}} if i < LOGGED_IN_FULL else {}),
                }
                for i, s in enumerate(scored)
            ],
        },
    )
