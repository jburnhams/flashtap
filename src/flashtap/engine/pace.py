"""Longer runs when a run is going well (from `utility@11`): the owner asked for a run of rounds that grows, up to
twice its length, while the learner is getting most right and quickly, and otherwise stays the length it was set to,
measured against the learner's own usual so it adjusts itself as they get better.

A run is the rounds between two stops: from the session's start (or its last break) to the next regular break
(`Config.break_every`), and the whole session up to its end (`Config.max_rounds`). Each has a set length, `base`; the
engine plays to `base * stretch(...)` instead, worked out again before every round past `base`, so a run that starts
going wrong stops as soon as it is no longer better than usual, and never goes past `LONGEST` times `base`.

**The learner's usual** (`Usual`, from their log before this session, so it moves as they play): the median time to a
first answer over their latest `RECENT_ANSWERS` timed first answers, and the average share right per run over their
latest `RECENT_RUNS` earlier sessions of at least `RUN_MIN` first answers. With fewer than `USUAL_RUNS` such sessions
there is no usual yet and every run is its set length.

**This run against it**: once the run has `RUN_MIN` first answers, its share right and its median time. A run better
than usual on both (as many right or more, and as quick or quicker) is stretched by how much better, the two ratios
multiplied: (share right / usual share) * (usual time / median time), up to `LONGEST`. Worse on either, it is not
stretched: getting more right slowly, or quickly but missing, is not the "most right and quickly" asked for.

Why speed may be read here when fluency (`learners/fluency.py`) is never fed into the estimates: this decides how long
to play, not what the learner knows, and it compares the learner only with themself, so a slow device or slow hands
move both sides alike. As in fluency, a first answer slower than `fluency.AWAY` was a pause and is left out of both
medians, and struck attempts count for nothing. The frustration break and the minutes cap are untouched: frustration
and duration are constrained, never traded (spec §12), so a stretched run still stops at three misses running and at
`Config.max_minutes`.
"""

import math
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from flashtap.learners.evidence import Event, ordered
from flashtap.learners.fluency import AWAY

LONGEST = 2.0  # a run plays to at most this many times its set length (the owner's "up to 2x")
RUN_MIN = 5  # first answers in a run before it is compared with the usual, and in a session before it counts as one
RECENT_ANSWERS = 60  # timed first answers the usual time is the median of
RECENT_RUNS = 10  # earlier sessions the usual share right is the average of
USUAL_RUNS = 3  # earlier sessions needed before there is a usual
FLOOR = 0.05  # the usual share right is taken as at least this, so a learner who got none right is not divided by 0


@dataclass(frozen=True)
class Usual:
    """A learner's usual pace before this session: the median seconds to a first answer, the average share right per
    run, and how many earlier runs that average is over."""

    seconds: float
    right: float
    runs: int


def _timed(seconds: Iterable[float]) -> list[float]:
    return [s for s in seconds if 0 <= s <= AWAY]


def usual(events: Iterable[Event], session: str) -> Usual | None:
    """The learner's usual from `events` (their log as the decision could see it), leaving out session `session`."""
    earlier = [e for e in ordered(events) if e.session_id != session and e.struck is None]
    times = _timed(e.seconds for e in earlier)[-RECENT_ANSWERS:]
    by_session: dict[str, list[bool]] = {}
    last: dict[str, int] = {}
    for i, e in enumerate(earlier):
        by_session.setdefault(e.session_id, []).append(e.first_correct)
        last[e.session_id] = i
    runs = [by_session[s] for s in sorted(by_session, key=lambda s: last[s]) if len(by_session[s]) >= RUN_MIN]
    runs = runs[-RECENT_RUNS:]
    if len(runs) < USUAL_RUNS or not times:
        return None
    return Usual(
        seconds=statistics.median(times),
        right=statistics.fmean(sum(r) / len(r) for r in runs),
        runs=len(runs),
    )


def stretch(answers: Sequence[bool], seconds: Sequence[float], u: Usual | None) -> float:
    """How many times its set length a run with these first answers (and their times) plays to: 1 to `LONGEST`."""
    times = _timed(seconds)
    if u is None or len(answers) < RUN_MIN or not times:
        return 1.0
    right = sum(answers) / len(answers)
    took = statistics.median(times)
    usual_right = max(u.right, FLOOR)
    if right < usual_right or took > u.seconds:
        return 1.0
    return min(LONGEST, (right / usual_right) * (u.seconds / max(took, 0.1)))


def length(base: int, factor: float) -> int:
    """A run's length: `base` stretched by `factor`, whole rounds, never shorter than `base`."""
    return max(base, math.floor(base * factor + 1e-9))
