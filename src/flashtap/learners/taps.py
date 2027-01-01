"""How a round was tapped, kept with its answer as a small summary and never as a recording (learning-research
`design/flashtap-way-forward.md`, "Tap and pointer tracking"), and the rushed mark read from it.

The summary exists to tell pace from knowing: a learner who taps a shut board, or who taps the moment it opens and
misses, has said more about hurry than about the skill. The plan's picker counts a rushed miss for less, so the mark
is built before the picker and from its first day nothing else reads it. The marks are facts about an answer and
about a sitting, shown to a grown-up; they are never a label for a learner.

Every time is in milliseconds from the moment the round was shown, by the device's own clock, so a wrong clock moves
them all together. No stream of pointer positions is taken: where the pointer went is not here.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

# One sitting cannot sensibly hold a round open longer than this; a larger time is a device that slept.
LONGEST_MS = 3_600_000
# What a summary keeps of a round: enough to see a sweep through the tiles, never a long recording.
MOST_TAPS = 50
MOST_SHUT = 1000
LONGEST_TILE = 256

# A first tap sooner than this after the board opened was not preceded by a look at the tiles (the plan's 1.5 s).
RUSHED_FIRST_MS = 1500
# This many taps on a shut board is tapping until something happens, not one early press.
RUSHED_SHUT = 3
# What a rushed miss counts for, beside a considered answer's 1, wherever an answer is weighed: the picker's day and
# chance (engine/picker.py), the skill estimate (learners/estimators.py `BKT` from version 3) and the engine's own
# (engine/model.py `Params.rushed`, utility@64 on). A guess until real play gives a number.
RUSHED_WEIGHT = 0.3
# A sitting is rushed when this many of its answers are, and they are at least this share of those that say.
SITTING_AT_LEAST = 3
SITTING_SHARE = 1 / 3


class Tap(BaseModel):
    """One tap that counted: when, and which tile."""

    at: int = Field(ge=0, le=LONGEST_MS)
    # Any option id a round can serve: a template's ids have no bound of their own, so the board cuts one at
    # this length and a summary can never be why an answer is refused.
    tile: str = Field(max_length=LONGEST_TILE)


class TapSummary(BaseModel):
    """What the board saw of one round's taps. Absent on a round that keeps none (an arrangement, a template board,
    the player, and every answer from before 0.128.0), which then gives no evidence of hurry either way."""

    shut: int = Field(default=0, ge=0, le=MOST_SHUT)  # taps while the board took none
    opened: int | None = Field(default=None, ge=0, le=LONGEST_MS)  # when the board began to take taps; None: never
    taps: list[Tap] = Field(default_factory=list[Tap], max_length=MOST_TAPS)  # each tap on a tile, in order
    pointer: Literal["mouse", "touch", "pen"] | None = None  # what the last press before the answer was made with


def first_after_open(t: TapSummary) -> int | None:
    """Milliseconds from the board opening to the first tap on a tile; None where either is not known."""
    if t.opened is None or not t.taps:
        return None
    return max(0, t.taps[0].at - t.opened)


def rushed(t: TapSummary | None, first_correct: bool) -> bool:
    """Whether the answer was rushed: the shut board was tapped again and again, or the first tap came at once and
    missed. A quick right answer is not rushed: a learner who knows it is allowed to be fast."""
    if t is None:
        return False
    quick = first_after_open(t)
    return t.shut >= RUSHED_SHUT or (not first_correct and quick is not None and quick < RUSHED_FIRST_MS)


def read(kept: Mapping[str, object] | None) -> TapSummary | None:
    """The summary as it was stored with an attempt."""
    return None if kept is None else TapSummary.model_validate(kept)


def rushed_days(answers: Iterable[tuple[str, date, Mapping[str, object] | None, bool]]) -> Counter[date]:
    """How many rushed sittings began on each day, from (sitting, day, stored summary, first answer right) in the
    order played. A sitting is judged whole and counted on the day of its first answer: one that runs past midnight
    is still one sitting, and cutting it at the date could hide three rushed answers as two and one."""
    whole: dict[str, list[tuple[Mapping[str, object] | None, bool]]] = {}
    began: dict[str, date] = {}
    for sitting, day, kept, right in answers:
        whole.setdefault(sitting, []).append((kept, right))
        began.setdefault(sitting, day)
    return Counter(began[s] for s, said in whole.items() if sitting_rushed(said))


def sitting_rushed(answers: Iterable[tuple[Mapping[str, object] | None, bool]]) -> bool:
    """Whether a sitting was rushed, from each answer's stored summary and whether its first answer was right.
    Answers with no summary say nothing and are left out of the share."""
    said = [(read(kept), right) for kept, right in answers if kept is not None]
    n = sum(rushed(t, right) for t, right in said)
    return n >= SITTING_AT_LEAST and n >= SITTING_SHARE * len(said)
