"""The Flashtap player's step rule (docs/player.md "The step rule"), in Python: the twin of the rule the Worker runs.

The player has no engine: it walks the journey Flashtap made with a fixed rule whose every number comes from the
journey (`Rule`), so tuning it is an overnight change with no deploy. This module is that rule, step for step, so
Flashtap can say what the player will do before it does it: the tests walk it through fixed answer sequences
(`tests/fixtures/step-rule.json`, which the Worker's own tests read too, milestone 4), and `rehearse` plays it with the
engine's simulated learners (`engine/simulate.py`) to see whether a rule's numbers suit them.

What it does, in order, after each answer (`Walk.answer`):

1. A review round moves nothing: it is there to keep a known skill, not to find a level.
2. A right answer adds to the run of right ones, a miss to the run of misses. `up_after` right in a row steps up (not
   past the top step), `down_after` missed in a row steps down (not below the first); either move starts both runs
   again.
3. The topic is done after `topic_rounds` rounds, or after `top_right` right answers at its top step.
4. At the lowest step, `skip_wrong` misses among the last `skip_window` answers there skip the topic: even its easiest
   rounds are out of reach today, which the next journey takes into account.
5. Every `review_every` rounds of topics, the next round is a review, from the review topics in turn.
6. Once every topic is done or skipped the journey starts again (`restart`), each topic one step above where it last
   ended (a skipped one where it started), in order or shuffled by `shuffle`, a small portable generator the Worker
   copies exactly.
7. A step whose made rounds have all been shown shows them again from the first, and says so (`repeat`): a second
   sight is weaker evidence, which the import keeps.

Clip failures (`clip_missing`) happen on a device and have no twin here.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from flashtap.learners.store import Move


class Rule(BaseModel):
    """The step rule's numbers, set per learner each night (`journey.rule_for`) and carried in the journey."""

    up_after: int = Field(default=1, ge=1, le=5)  # right in a row before a step up
    down_after: int = Field(default=1, ge=1, le=5)  # missed in a row before a step down
    topic_rounds: int = Field(default=10, ge=1, le=100)  # rounds before a topic is done
    top_right: int = Field(default=3, ge=1, le=100)  # right answers at the top step that finish a topic early
    skip_wrong: int = Field(default=3, ge=1, le=20)  # misses among the last `skip_window` at the lowest step: skip
    skip_window: int = Field(default=4, ge=1, le=20)
    review_every: int = Field(default=6, ge=0, le=100)  # topic rounds between review rounds; 0: no reviews
    order: Literal["in_order", "shuffled"] = "in_order"  # the order of each pass after the first


@dataclass(frozen=True)
class Shape:
    """What the rule needs to know about a topic: its top step, where it starts and how many rounds each step has."""

    start: int
    rounds: Sequence[int]  # made rounds at each step, from step 0; a review topic has rounds at its start step only

    @property
    def top(self) -> int:
        return len(self.rounds) - 1


@dataclass(frozen=True)
class Play:
    """The next round to show: topic `topic` (or review topic, if `review`), at `step`, its `index`th made round."""

    topic: int
    review: bool
    step: int
    index: int
    repeat: bool  # every made round at this step was shown already: this one is shown again


@dataclass(frozen=True)
class Moved:
    """A move on the path, as the player logs it (`activity.PathEvent`)."""

    kind: Move
    topic: int  # the topic it concerns; -1 for a restart, which concerns them all
    step_from: int | None = None
    step_to: int | None = None


def _mulberry32(seed: int, n: int) -> list[float]:
    """`n` draws in [0, 1) from mulberry32 seeded with `seed` (32 bits): the same numbers the Worker's TypeScript
    gets with `Math.imul`, so a shuffled pass is the same pass on both."""
    out: list[float] = []
    a = seed & 0xFFFFFFFF
    for _ in range(n):
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        out.append(((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296)
    return out


def shuffle(items: Sequence[int], seed: int) -> list[int]:
    """Fisher-Yates over `items` with `_mulberry32(seed)`: from the last place down, swap with a place at or before."""
    out = list(items)
    draws = _mulberry32(seed, len(out))
    for i in range(len(out) - 1, 0, -1):
        j = int(draws[len(out) - 1 - i] * (i + 1))
        out[i], out[j] = out[j], out[i]
    return out


@dataclass
class Walk:
    """One learner's walk through one journey: everything the Worker keeps between rounds, and the rule over it."""

    topics: Sequence[Shape]
    reviews: Sequence[Shape]
    rule: Rule
    seed: int = 0  # the journey's shuffle seed
    order: list[int] = field(default_factory=list[int])  # this pass's topics, in play order
    at: int = 0  # place in `order`
    passes: int = 0
    step: int = 0
    right_run: int = 0
    wrong_run: int = 0
    rounds: int = 0  # rounds of the current topic
    top_right: int = 0  # right answers at its top step
    lowest: list[bool] = field(default_factory=list[bool])  # its last answers at step 0, oldest first
    since_review: int = 0
    next_review: int = 0
    ended: dict[int, int] = field(default_factory=dict[int, int])  # topic -> the step its last pass ended at
    skipped: set[int] = field(default_factory=set[int])  # topics skipped in their last pass
    shown: dict[tuple[bool, int, int], int] = field(default_factory=dict[tuple[bool, int, int], int])
    pending: Play | None = None

    def __post_init__(self) -> None:
        if not self.topics:
            raise ValueError("a journey needs at least one topic")
        if not self.order:
            self.order = list(range(len(self.topics)))
            self._enter()

    @property
    def topic(self) -> int:
        return self.order[self.at]

    def _enter(self) -> None:
        """Start the current topic: at its starting step on the first pass, else one above where it last ended."""
        t = self.topics[self.topic]
        if self.passes == 0 or self.topic not in self.ended:
            self.step = t.start
        elif self.topic in self.skipped:
            self.step = self.ended[self.topic]
        else:
            self.step = min(t.top, self.ended[self.topic] + 1)
        self.right_run = self.wrong_run = self.rounds = self.top_right = 0
        self.lowest = []

    def next(self) -> tuple[Play, list[Moved]]:
        """The next round to show, and the moves showing it makes (a `repeat`)."""
        review = self.rule.review_every > 0 and bool(self.reviews) and self.since_review >= self.rule.review_every
        if review:
            i = self.next_review % len(self.reviews)
            topic, step, made = i, self.reviews[i].start, self.reviews[i].rounds[self.reviews[i].start]
        else:
            topic, step, made = self.topic, self.step, self.topics[self.topic].rounds[self.step]
        if made < 1:
            raise ValueError(f"{'review ' if review else ''}topic {topic} has no rounds at step {step}")
        key = (review, topic, step)
        n = self.shown.get(key, 0)
        self.shown[key] = n + 1
        play = Play(topic=topic, review=review, step=step, index=n % made, repeat=n >= made)
        self.pending = play
        return play, [Moved(Move.REPEAT, -1 if review else topic, step, step)] if play.repeat else []

    def answer(self, right: bool) -> list[Moved]:
        """Take the first answer to the round `next` gave, and return the moves it leads to, in order."""
        play = self.pending
        if play is None:
            raise ValueError("answer comes after next")
        self.pending = None
        if play.review:
            self.since_review = 0
            self.next_review += 1
            return []
        self.since_review += 1
        self.rounds += 1
        moves: list[Moved] = []
        t, topic, was = self.topics[self.topic], self.topic, self.step
        if right:
            self.right_run, self.wrong_run = self.right_run + 1, 0
            if was == t.top:
                self.top_right += 1
        else:
            self.right_run, self.wrong_run = 0, self.wrong_run + 1
        if was == 0:
            self.lowest = [*self.lowest, right][-self.rule.skip_window :]
        if self.right_run >= self.rule.up_after and self.step < t.top:
            self.step += 1
        elif self.wrong_run >= self.rule.down_after and self.step > 0:
            self.step -= 1
        if self.step != was:
            moves.append(Moved(Move.STEP_UP if self.step > was else Move.STEP_DOWN, topic, was, self.step))
            self.right_run = self.wrong_run = 0
            self.lowest = []
        if was == 0 and self.step == 0 and self.lowest.count(False) >= self.rule.skip_wrong:
            moves.append(Moved(Move.SKIP, topic, 0, 0))
            self.skipped.add(topic)
            moves.extend(self._leave())
        elif self.rounds >= self.rule.topic_rounds or self.top_right >= self.rule.top_right:
            moves.append(Moved(Move.TOPIC_DONE, topic, self.step, self.step))
            self.skipped.discard(topic)
            moves.extend(self._leave())
        return moves

    def _leave(self) -> list[Moved]:
        """Leave the current topic for the next, starting a new pass after the last."""
        self.ended[self.topic] = self.step
        self.at += 1
        moves: list[Moved] = []
        if self.at >= len(self.order):
            self.passes += 1
            self.at = 0
            ordered = list(range(len(self.topics)))
            self.order = shuffle(ordered, self.seed + self.passes) if self.rule.order == "shuffled" else ordered
            moves.append(Moved(Move.RESTART, -1))
        self._enter()
        return moves
