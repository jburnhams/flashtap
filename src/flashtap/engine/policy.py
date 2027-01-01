"""The scheduler (spec §12): what a learner plays next, and why.

Each call looks at the learner's knowledge (`model.Knowledge`, folded from their whole log and any grown-up's
overrides), what they have said they like (`likes`, engagement.preferences) and at this session so far, and returns
one decision: a round, a choice between two rounds for the learner to pick, an offered break, or the end of the session.

1. **Limits first, never traded** (§12: "constrain frustration and session duration rather than trading them"): the
   session ends at `Config.max_rounds` rounds or `max_minutes` minutes; a break is offered every `break_every` rounds
   (0: never) and after `FRUSTRATED` first answers missed in a row, whatever the settings say. The grown-up sets the
   first three (Settings, Sessions); the frustration break is not theirs to turn off.
2. **Candidates**: one per kind of round, aimed at the skill it is written to assess (its primary). Each is labelled
   with what it would do for that skill: a `placement_probe` while the learner has little evidence, `introduce` for a
   skill with none, `practise` until BKT's estimate reaches `MASTERED`, `spaced_review` once a mastered skill's recall
   has faded below `DUE`, else `consolidate`.
3. **Eligibility**: a candidate is set aside (and logged with why) when a strong prerequisite has evidence of not being
   known yet (`prerequisite_gap`), when two misses in a row make it a likely third (`frustration_guard`), or when it was
   the last two rounds (`just_played`); from `utility@17` also when its area has had its share of the last rounds
   (`area_full`) or a skill introduced just before is still new (`new_lately`): see 17; from `utility@23` also when
   its topic is further along the pathway than the learner has reached (`later_on_path`), when enough topics are being
   learnt already (`learning_enough`), or when the run is due a topic they know (`familiar_due`): see 23.
4. **Utility**, the spec's sum: expected learning (how far from known, times how ready its prerequisites are),
   information (the entropy of the predicted answer, weighted up during placement and by how many unseen skills the
   graph would place from it), retention need, enjoyment (a success chance near three in four, and a change of
   mechanic, and what they have said they like: `liked`, a kind's preference from -1 to 1), minus frustration risk and
   recent repetition, plus a diagnostic bonus for a contrast after a miss (below). A preference only nudges: it is
   weighed with enjoyment, under the same limits, and never outweighs a prerequisite gap or the frustration guard.
5. **Seeded exploration**: a softmax over the utilities at temperature `tau`, mixed with `epsilon` of a uniform pick so
   every eligible candidate has a known, non-zero chance. The draw comes from a generator seeded by the session and the
   decision's number, so a replay makes the same pick, and every candidate is logged with its components and its
   probability, which is what an unbiased offline evaluation of another policy needs (§14).
6. **A choice of two** (§12 "offer choice", P4): every `choice_every` rounds (0: never) the decision is a choice
   instead of a round: the drawn candidate and the open candidate with the best utility among the other mechanics (or,
   with only one mechanic open, the other kinds), shown to the learner side by side. Which one they pick is theirs,
   recorded on the decision (`sessions.pick`) and read back as a preference. The logged probability is the draw's: the
   second offer follows from the first.
7. **Asking how it was**: a decision whose round is the `rate_every`th of the session (0: never) says `rate`, and
   Play shows the three faces after it. Optional: Next works without a face.

8. **Steps of difficulty** (§6, from `utility@4`): each candidate is made at the step its kind's stair has reached
   (`model.Stair`), one step easier after `GUARDED` misses in a row, and the round lays out that step's number of
   choices. A kind with no stair yet starts at the easiest step, or halfway up when its skill is already known
   (`MASTERED`, from the learner's own answers, the graph or a grown-up), so a learner who can already do it is not
   walked up from the bottom (§13 "rapid acceleration"). The step decides the chance of a lucky answer in `p_right`.
   From `utility@9` a stair moves on every first answer, up when right and down when missed (`model.Params.up`,
   `down`), so a learner who can do it is at a kind's hardest step within a few rounds. From `utility@10` the step up
   needs two or three right in a row while a quarter or half of the learner's last eight first answers, over every
   kind, were missed (`model.Knowledge.up`), so struggling in one area slows the climb in all of them.
   From `utility@13` a right first answer that was slow against the learner's own times on the kind holds its stair,
   and a very slow one eases it a step, unless similar ones went quickly before (`model.Knowledge.pace`); a round one
   step easier after such an answer says `eased_after_slow`.
   The grown-up's number of choices (`Config.choices`) is for the rounds they pick by hand and for decisions of
   `utility@3` and before, which replay with it.

9. **Checking a misconception** (§16 "misconception discrimination", from `utility@5`): a misconception the learner's
   wrong taps have shown and not since cleared (`Knowledge.mistakes`, `learners/misconceptions.py`) gives a bonus to
   each kind of round that can offer its trap at the step it would be played at (`mistakes.PROBES`): more while
   suspected, half while it could still be luck. A candidate checks one at a time, the suspected first. Picked, its
   round's seed is the first of `PROBE_TRIES` drawn from a generator of its own (the decision's key and the kind) whose
   round does offer the trap, so the draw that picked it and the seeds after it are the same as without a probe, and a
   replay finds the same seed. If none does, the round is played without one and the rationale does not claim it. The
   frustration guard still comes first: a probe is a round that could go wrong.

10. **Transfer probes** (§12 "transfer probe", §13 "progress when ... transfer probes pass", from `utility@6`): a
   transfer kind (`rounds.HELD_OUT`, a second form of one skill) is held out of practice. Its candidate is set aside
   (`held_out`) unless its skill is rated known (`MASTERED`) with at least `CHECK_AFTER` right answers of its own in
   the practice kinds and has not passed its check yet (`learners/transfer.py`: the latest two transfer answers
   right); then it is a `transfer_probe`, with a bonus (`Weights.transfer`) for what passing would tell, and every
   other term as usual, so the frustration guard and the limits still come first. A check that is missed stays open
   and comes back after more practice like any other candidate. The never-stuck fallback never opens a held-out kind.
   `utility@5` and before do not weigh the transfer kinds at all, and still replay.

11. **Opening rounds by success** (§13 "progress when mastery evidence ... is sufficient", from `utility@7`): a kind
   of round is set aside (`not_yet`) until the learner has shown, by answers of their own or a grown-up's "can do
   it", every skill it needs that another practice kind teaches: the strong prerequisites of each skill it names, and
   each secondary or confound skill that is some practice kind's primary (Shapes needs the colour words, Counting
   needs the numerals matched). Shown means rated known (`MASTERED`) with evidence of its own, never inferred from the
   graph, so a learner moves up only by succeeding. The first-steps kinds (`packs/starter.toml`: same picture, colour,
   letter, number) need nothing, so a new learner begins there, at two tiles, and every other kind opens one
   prerequisite at a time, at its own easiest step. Answers in a kind's own skill do not open it: a learner who
   played it by hand, or before 0.14.0, or answered its skill in another kind (Sounds and Listen share theirs), still
   shows what it waits on first, which a learner who can is quick to do. The never-stuck fallback opens a `not_yet`
   kind only when nothing else at all can be played. `utility@6` and before neither weigh the first-steps kinds nor close any kind.

12. **Longer runs when going well** (from `utility@11`, `pace.py`): a run (to the next regular break, and the whole
   session to its `max_rounds`) that is going better than the learner's usual, as many right or more and as quick
   or quicker, plays on past its set length, in proportion to how much better and up to twice it, worked out again
   before each round past the set length. Each such round says `longer_run`, as does the break or end that stops it.
   The frustration break and the minutes cap stay as they are. `utility@10` and before stop at the set lengths.

13. **A mix of steps in every run** (from `utility@13`): the owner asked that a run never feel hard all the way
   through. A stair stands one step above the learner's last right answer at it, so every round at it is a stretch.
   The session's first round (`warm_up`), and any round after `MIX` stretches in a row (`breather`), is a breather: every candidate is laid
   out a step below its stair (the step they last got right), and the bonus for what is not known yet (`Weights.ahead`)
   is left out, so a kind they know is likelier to come up. A round is not a stretch when it was a breather, eased
   (after misses, or a slow answer, or a step down), on a known skill (`consolidate`, `spaced_review`) or at its
   kind's easiest step; so at most
   `MIX` hard rounds come in a row. A breather speaks for no stair unless it is missed (`model.Stair.climb`), so it
   does not slow the climb. Its "why this round" says so ("The last two rounds were hard ones, so this one is a step
   easier, to balance them out"), in place of "not the top pick", as the owner asked: the step is the reason, whatever
   drew its kind. `utility@12` and before play every round at its stair.

14. **Learned weights** (from `utility@14`, `features.py`, `learned.py`, docs/learned-policy.md): the owner asked for a
   model choosing each round from many features by what best helps learning overall. Each candidate's features (the
   learning terms above and 21 more) are weighed by a fit to the learner's progress after the rounds chosen before,
   which starts from these hand-set weights and is served (`Config.fit`, snapshotted when the session starts) only
   once an offline check on the latest decisions and a play-off on simulated learners both say it does better. It
   replaces only the learning terms; enjoyment, frustration, repetition, every limit, guard and set-aside, and the
   exploration stay as they are. A session with no fit decides exactly as `utility@13`, which still replays.

15. **Days and months** (from `utility@15`, packs/time.toml): the days and months kinds, which wait on the first words
   and Missing number (`TIME_WAITS`), the week before the year. `utility@14` and before weigh none of them.

16. **Clocks** (from `utility@16`, kinds/clocks.py): o'clock and half past, quarter past and to, five minutes, each
   waiting on the one before and, like every time kind, on the first words and Missing number. `utility@15` and before
   weigh none of them.

17. **Telling the time in full** (from `utility@17`, kinds/timekeeping.py): setting a clock's hands, digital and
   analogue, to the minute, later and earlier, how long, time facts, parts of the day, the day in order, the 24-hour
   clock and Roman numerals, each waiting on the skills its pack names and, like every time kind, on the first words and
   Missing number. `utility@16` and before weigh none of them.

   **A balance of areas**, from the same version (the owner, 2026-11-29: "it's now only showing or mostly only showing
   time/dates questions ... especially with a new topic shouldnt overload a learner ... need to ensure a balance of
   Qs"). Every time kind opened at once is a new skill with everything to learn, so each scored high, and with 40 of
   the 76 kinds about time even the uniform share of the draw went mostly to time. So, from `utility@17`: each kind
   belongs to an area (`AREAS`: time, number, shapes, letters and sounds, words); an area that had `AREA_MOST` of the
   last `AREA_WINDOW` rounds is set aside while another area has a kind open (`area_full`); a new skill is not
   introduced while one introduced in the last `NEW_GAP` rounds is still new to the learner (`new_lately`), so a new
   topic comes in a kind at a time between familiar rounds; and the uniform share of the draw is spread over the open
   areas first, then the kinds in each. Both set-asides go first when nothing else is open, so a learner is never
   stuck, and `utility@16` and before decide without them.

18. **Halves and quarters** (from `utility@18`, kinds/fractions.py, packs/fractions.toml): of a shape, of an amount, and
   sharing fairly. Each waits on the skills its pack names: a half of a shape on naming shapes, a quarter on a half, an
   amount on giving a number (the shape only helps it: the research graph's `facilitates`, the owner, 2026-12-03). From the same version the clock's quarter past and to wait on a quarter
   of a shape (an edge in packs/time.toml; the owner, 2026-11-29: halves and quarters "first"), so the quarter clock
   kinds open after it. `utility@17` and before weigh none of them and are remade on the graph without their skills,
   which takes the new edge away with them.

23. **A pathway, and old topics mixed in** (from `utility@23`, `pathway.py`): the owner (2026-11-30): new topics were
   "exposed to the learner irrespective of difficulty - need to have a sense of where everything fits on an overall
   pathway and only introduce new topics after their prerequisites not all at once", and "the learner should still be
   getting the old topics and Qs mixed in, even if thought ready for newer stuff, dont go full on". So every practice
   kind sits in one of a few ordered bands (`pathway.BANDS`), and a kind whose band is past the furthest the learner
   has reached (`pathway.reached`: most of the band before shown) is set aside (`later_on_path`), as a kind whose
   skills are not shown is; while `LEARNING_MOST` skills are being learnt (answered, not yet shown) no other is
   introduced (`learning_enough`); and when `FAMILIAR_AFTER` of the last `FAMILIAR_WINDOW` rounds were on skills not
   yet shown, the next is one they know (`familiar_due`), so at least a third of a run is on what they can already do.
   The last two go first when nothing else is open, and a later band opens only when nothing at all can be played,
   so a learner is never stuck. `utility@22` and before decide without any of them, so they replay. From `utility@39`
   a variety override lifts `learning_enough` and the next band while no kind to learn is open: see 39.

25. **The bundle's bands** (from `utility@25`, `pathway.py`): each kind sits in the band its primary skill has in the
   curriculum bundle (eight bands, where the hand placement had seven), so the pathway has one description; `utility@23`
   and `@24` keep the hand placement and replay. Fourteen kinds move: Same coin, heavier, fuller, longer, halves, months and 3-D shapes move earlier,
   Day order, Missing day and Missing month sit in L1.1, and the four late clock kinds move to the final band (the owner chose to follow the bundle, 2026-12-04).

39. **A variety override** (from `utility@39`, `_variety`): the owner (2026-12-09), after a learner was left with only
   known kinds: "an overriding variety rule which always allows new ones to be shown". When every kind to learn is
   closed or held back only by the pacing (`learning_enough`, a band after the furthest reached), the pacing is lifted
   for those kinds, the next band only, and not for a kind the frustration guard or missing sounds also hold back. A
   prerequisite not shown (`not_yet`), a gap and held-out kinds stay closed. Its picks say `variety_override`.

59. **Variety, coverage and a taste of harder** (from `utility@59`): the owner (2026-12-15), after "Same first sound" took 29
   of 52 rounds: `learning_enough` is gone; a kind with `KIND_MOST` of the last `KIND_WINDOW` rounds waits while another is
   open (`kind_full`); every `COVER_EVERY`th round is a kind never given, whatever the soft rules say (`coverage`); a draw of
   `taste_chance` is a taste of the lowest closed band, its chance following the results on such kinds (`taste_of_harder`);
   a kind never given earns `Weights.novelty`; misses on a kind among its last `MISS_WINDOW` answers cost `Weights.kind_misses`
   each, and only `HARD_MISSES` in a row still set it aside. The hard rules that remain and the ones to turn into weights
   are listed in docs/engine-rules.md.

60. **Stories and lessons paused** (from `utility@60`): the owner (2026-12-15): "disable stories and lessons for now; the content
   is good, the issue is how they are presented and the difficulty levels". No story kind (`story_*`) and no lesson kind
   (`lesson_*`) is offered; 59 and before replay with them. The content, the pack and the Stories screens stay.

**Diagnostic contrasts** (§12): after a missed round, a candidate that shares a skill with it but leaves out another
(Missing number after Counting: the numerals without the counting) isolates a cause; it gets a bonus for how uncertain
the shared skills still are, and the rationale says so. A frustrated learner gets a break first, never more diagnosis.

Every number here is a starting point, logged with the decision so a replay or a fit later can change them openly.
"""

import bisect
import itertools
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field
from strata_python import recommend

from flashtap import content, lessonmodes, mistakes, rounds
from flashtap.engine import pathway, template_policy
from flashtap.engine.features import Learned
from flashtap.engine.features import score as learned_score
from flashtap.engine.model import (
    CALM_STAIR,
    LUCKY_TAP,
    QUICK_STAIR,
    SHAPE,
    SHAPES,
    SLOW_STAIR,
    WHOLE_MISS,
    Graph,
    Knowledge,
    Params,
    RoundShape,
)
from flashtap.engine.pace import Usual, length, stretch
from flashtap.learners.misconceptions import MisconceptionStatus as Status
from flashtap.mechanics import SEED_LIMIT, Mode

if TYPE_CHECKING:
    from flashtap.templates.runtime import RuntimeTemplate

MASTERED = 0.85  # BKT's estimate at which practice turns to review; the Learner screen's "independent" threshold
DUE = 0.5  # recall below which a mastered skill is brought back
PLACING = 12  # counted answers, over every skill, before placement probes give way to teaching
MIX = 2  # stretches in a row before a breather (utility@13): one round in three, at least, is not hard
FRUSTRATED = 3  # first answers missed in a row that end in an offered break
GUARDED = 2  # misses in a row after which only rounds likely to go right are offered
CHECK_AFTER = 3  # right answers in its practice kinds before a known skill is checked in its transfer kind
PROBE_TRIES = 100  # seeds tried for a round that offers a misconception's trap (the rarest, in Sounds, is 1 in 14)


class Action(StrEnum):
    ROUND = "round"
    CHOICE = "choice"
    BREAK = "break"
    END = "end"


class Why(StrEnum):
    """Rationale codes (§15 "validated item + rationale codes"): what a decision is for."""

    PLACEMENT = "placement_probe"
    INTRODUCE = "introduce"
    PRACTISE = "practise"
    REVIEW = "spaced_review"
    CONSOLIDATE = "consolidate"
    CONTRAST = "diagnostic_contrast"
    EASIER = "easier_after_misses"
    EXPLORE = "exploration"
    BREAK_DUE = "break_due"
    FRUSTRATION = "frustration_break"
    CAP_ROUNDS = "session_cap_rounds"
    CAP_MINUTES = "session_cap_minutes"
    OFFER = "offered_choice"
    LIKED = "liked"  # what they said they like moved it up
    STEP_UP = "step_up"  # a step harder than their last round of this kind
    STEP_DOWN = "step_down"  # a step easier than their last round of this kind
    PROBE = "misconception_probe"  # it offers the tap a misconception they may have predicts (utility@5 on)
    TRANSFER = "transfer_probe"  # a known skill asked in its second, held-out form (utility@6 on)
    LONGER = "longer_run"  # past the run's set length, as it is going better than usual (utility@11 on)
    SLOWER = "eased_after_slow"  # a step easier, as their last one of this kind took them much longer (utility@13 on)
    BREATHER = "breather"  # a step below its stair after hard ones, to balance them out (utility@13 on)
    VARIETY = (
        "variety_override"  # nothing to learn was open, so new topics the pacing rules held back came in (utility@39)
    )
    TASTE = "taste_of_harder"  # a kind from a band they have not reached, for a taste: its result says how much more to show (utility@59)
    WARM_UP = "warm_up"  # a step below its stair as the session's first round (utility@13 on)
    TRIAL_CALIBRATION = "trial_calibration"  # T1 canary calibration probe on a verified_clean revision (utility@63 on)
    TRIAL_RAMP = "trial_ramp"  # T2 canary ramp round on a verified_clean revision (utility@63 on)
    MADE = "made_ahead"  # one of the rounds made overnight, chosen by the picker (`engine/picker.py`, since picker@1)
    STORED = "as_stored"  # a built-in kind's round made from its stored version, as a made round of a revised kind is
    WATCH = "on_watch"  # a made round of a ready draft that has never been live (`engine/marks.py`)
    GENTLE = "gentle_opener"  # the first question after time away: a likely right answer on a kind they know
    BACK = "missed_before"  # missed earlier today with no second try: back once, after a few other rounds
    FOLLOW = "same_after_miss"  # another round of the kind and step just missed, straight after it (picker@5)
    AGAIN = "seen_again"  # the day's set had been played through, so a round shown before came round


TRIAL_WHYS: frozenset[Why] = frozenset({Why.TRIAL_CALIBRATION, Why.TRIAL_RAMP})


def is_trial_rationale(rationale: Sequence[str | Why]) -> bool:
    """Return True when a decision's rationale marks it as a canary trial round (`utility@63+`)."""
    return any(w in TRIAL_WHYS for w in rationale)


def from_template(rationale: Sequence[str | Why]) -> bool:
    """Whether a decision's round is built from the template store even where its kind is a built-in one. Without it a
    built-in kind is built from the version it was stored with first, which is what the old decisions replay."""
    return is_trial_rationale(rationale) or Why.STORED in rationale


class SetAside(StrEnum):
    PREREQUISITE = "prerequisite_gap"
    FRUSTRATION = "frustration_guard"
    REPEAT = "just_played"
    HELD_OUT = "held_out"  # a transfer kind whose skill is not due a check (utility@6 on)
    NOT_YET = "not_yet"  # a skill it needs has not been shown yet (utility@7 on)
    AREA_FULL = "area_full"  # its area had its share of the last rounds while another area is open (utility@17 on)
    NEW_LATELY = "new_lately"  # a skill introduced in the last rounds is still new (utility@17 on)
    LATER = "later_on_path"  # its band is past the furthest the learner has reached (utility@23 on)
    LEARNING_ENOUGH = "learning_enough"  # enough skills are being learnt already to bring in another (utility@23 on)
    FAMILIAR_DUE = "familiar_due"  # the run is due a round on a skill they know (utility@23 on)
    UNVOICED = "sounds_unvoiced"  # it says sounds in a row and one has no clip yet (utility@23 on)
    DRAFT = (
        "draft"  # the kind is not marked live (`kindstatus`): built and playable by hand, never chosen (utility@61 on)
    )
    DISABLED = "disabled"  # temporarily disabled while spoken-phoneme recordings are prepared (utility@24 on)
    KIND_FULL = "kind_full"  # this kind had its share of the last rounds while another is open (utility@59 on)
    STRETCH_OTHER = "taste_turn"  # a taste of a harder band is this round's turn, so the others wait (utility@59 on)
    COVERAGE = "coverage"  # it is a round for a kind they have never been given, the run's turn (utility@59 on)


# The set-asides that only space things out: the second of a choice may come from them (utility@17, @23).
SOFT = frozenset(
    {
        SetAside.AREA_FULL,
        SetAside.NEW_LATELY,
        SetAside.LEARNING_ENOUGH,
        SetAside.FAMILIAR_DUE,
        SetAside.KIND_FULL,
        SetAside.COVERAGE,
        SetAside.STRETCH_OTHER,
    }
)

# What makes a round played not a stretch, for utility@13's mix: a breather, a step eased, or a skill already known.
EASY = frozenset({Why.BREATHER, Why.WARM_UP, Why.EASIER, Why.STEP_DOWN, Why.SLOWER, Why.CONSOLIDATE, Why.REVIEW})


class TrialSlotSnapshot(BaseModel):
    """Immutable session-start snapshot of an active canary trial slot for deterministic `utility@63+` replay."""

    template_id: str
    version: int = Field(ge=1)
    stage: Literal["calibration", "ramp"]
    band: int = Field(ge=0)
    primary_skill: str
    steps_count: int = Field(default=1, ge=1)
    step_choices: list[int | None] | None = None
    ahead_of_band: bool = False
    is_live_refinement: bool = False
    snapshots: dict[str, str] | None = None
    run_id: str | None = None
    revoked_at_seq: int | None = None


class GameSlot(BaseModel):
    """A game played in the session (`games.py`), before the round of decision `seq`, in place of `rounds` rounds. Only
    the decisions after it count it, so a replay of an earlier one still sees the session as it was."""

    seq: int = Field(ge=0)
    rounds: int = Field(ge=1)


class Config(BaseModel):
    """A session's settings, snapshotted when it starts (§15 "consent/config snapshot"), so a replay uses the same."""

    choices: int = Field(ge=2, le=8)
    tries: int = Field(ge=0)
    max_rounds: int = Field(default=20, ge=1)
    max_minutes: int = Field(default=15, ge=1)
    break_every: int = Field(default=10, ge=0)  # 0: no regular breaks (the frustration break stays)
    # 0, not the settings' defaults, so a session snapshotted before 0.8.0 (which has neither) replays as it ran.
    choice_every: int = Field(default=0, ge=0)
    rate_every: int = Field(default=0, ge=0)
    # The learned weights the session plays with (utility@14 on, `features.py`, `learned.py`): the fit the server was
    # serving when the session started, if its offline check passed; None plays the hand-set weights.
    fit: Learned | None = None
    # utility@23 on: the phonics sounds with no clip yet (`voice.sound_rows`), so a kind that says sounds in a row waits
    # for them (`SAYS_SOUNDS`): the browser can only describe a sound by a word it is heard in, and in Sound talk that
    # word is often the answer ("the first sound in bus" for the b of bus; the owner, 2026-11-30)
    unvoiced: list[str] = Field(default_factory=list[str])
    # utility@61 on: the kinds marked live when the session started (`kindstatus.live_modes`); any other kind is a draft and
    # is never chosen. None: nothing has been decided (a fresh install, a test, a session from before 0.109.0): every kind.
    live: list[str] | None = None
    # utility@59 on: the kinds whose round could not be built or saved for this session (`sessions.next_decision` adds
    # one when a decision fails and decides again), set aside as `disabled` so the learner skips it, not the session.
    broken: list[str] = Field(default_factory=list[str])
    # The kinds and templates on the hold list (`marks.held_now`), set aside as `disabled` too; added to at each decision
    # (`sessions.next_decision`) with that decision's number, so the ones before it replay without (`as_at`), and a
    # session begun before 0.147.0, which has none, replays as it ran.
    held: dict[str, int] = Field(default_factory=dict[str, int])
    # utility@63 on: WIP caps and immutable session-start snapshot of active canary trial slots (`review-and-trial.md`).
    # 0 since the two-stage trial was retired (0.143.0): nothing draws one unless a logged session says otherwise.
    trial_max_active: int = Field(default=0, ge=0, le=20)
    trial_max_per_band: int = Field(default=2, ge=0, le=20)
    trial_candidates: list[TrialSlotSnapshot] | None = None
    games: list[GameSlot] = Field(default_factory=list[GameSlot])

    def game_rounds(self, seq: int) -> int:
        """The rounds that games had taken the place of when decision `seq` was made."""
        return sum(g.rounds for g in self.games if g.seq < seq)

    def as_at(self, seq: int) -> "Config":
        """The config decision `seq` was made with: a kind put on hold later in the session was still open to it."""
        then = {i: since for i, since in self.held.items() if since <= seq}
        return self if len(then) == len(self.held) else self.model_copy(update={"held": then})


class Candidate(BaseModel):
    mode: str
    skill: str  # the primary skill it would give evidence on
    action: Why
    contrast: bool
    p_right: float
    learning: float
    information: float
    retention: float
    enjoyment: float
    frustration: float
    repetition: float
    diagnostic: float
    liked: float = 0.0  # the kind's preference, -1 to 1 (absent from decisions before 0.8.0, which had none)
    level: int | None = None  # the step it would be played at (None before utility@4: the grown-up's choices)
    stepped: int = 0  # 1 a step harder than their last round of this kind, -1 easier, 0 the same or none before
    probe: str | None = None  # the misconception it would check (utility@5 on); None: none, or before
    misconception: float = 0.0  # the bonus for checking it: 1 suspected, 0.5 unclear
    breather: bool = False  # laid out a step below its stair, to mix the run (utility@13 on)
    slowed: bool = False  # its stair last stepped down after a slow right answer, not a miss (utility@13 on)
    utility: float
    probability: float  # of being picked; 0 when set aside
    set_aside: SetAside | None
    template_id: str | None = None  # DB template id (utility@62 on; None on utility@1..61)
    target_skill: str | None = None  # dynamic target skill (utility@62 on)
    group: str | None = None  # variety/balance area forwarded to recommend.Activity (utility@62 on)


class Offer(BaseModel):
    """One of the two rounds a choice offers: enough to rebuild it, and why it was put forward."""

    mode: str
    version: int
    content: dict[str, int]
    choices: int
    seed: int
    skill: str
    rationale: list[Why]
    level: int | None = None  # the step of difficulty (utility@4 on); with the five above it rebuilds the round
    probe: str | None = None  # the misconception its round offers the trap of, when picked to check it (utility@5)
    template_id: str | None = None
    target_skill: str | None = None
    snapshots: dict[str, str] | None = None


class Choice(BaseModel):
    """One decision as the policy made it: what is logged, what a replay must reproduce."""

    policy: str
    action: Action
    mode: str | None = None
    version: int | None = None
    content: dict[str, int] | None = None  # the packs the round draws from, as its attempt will record them
    choices: int | None = None
    seed: int | None = None
    level: int | None = None  # the round's step of difficulty (utility@4 on)
    probe: str | None = None  # the misconception the round checks (utility@5 on)
    skill: str | None = None
    rationale: list[Why]
    probability: float  # of this pick: 1 for a break or an end, which are rules, not draws
    candidates: list[Candidate] = Field(default_factory=list[Candidate])
    offers: list[Offer] | None = None  # a choice's two rounds, the drawn one first
    rate: bool = False  # ask how its round was once it is over
    template_id: str | None = None
    target_skill: str | None = None
    snapshots: dict[str, str] | None = None

    def offered(self, i: int | None) -> Offer | None:
        return self.offers[i] if self.offers is not None and i is not None and 0 <= i < len(self.offers) else None


class Logged(Choice):
    """A decision as stored and exported: the choice, where it was made and when, and for a choice what was picked."""

    id: str
    session_id: str
    seq: int
    at: datetime
    picked: int | None = None
    picked_at: datetime | None = None

    def played(self) -> str | None:
        """The kind of round this decision put in front of the learner: a round's, a picked offer's, else None."""
        if self.action is Action.ROUND:
            return self.mode
        o = self.offered(self.picked)
        return o.mode if self.action is Action.CHOICE and o is not None else None

    def eased(self) -> bool:
        """Whether the round it put in play was not a stretch (utility@13's mix): a breather, eased, on a known skill,
        or at its kind's easiest step, which no breather can go below."""
        o = self.offered(self.picked)
        why = set(self.rationale) | set(o.rationale if o is not None else [])
        level = o.level if o is not None else self.level
        return bool(why & EASY) or level == 0


@dataclass(frozen=True)
class Past:
    """The session so far, oldest first: its start, each decision's action and the kind it put in play (a choice's
    picked offer; None for a choice not picked, a break or an end), each attempt's first answer and kind. Attempts,
    not decisions, say what was missed: a round can be left unanswered. `seconds` is each of those answers' time to
    the first answer, and `usual` the learner's usual pace before this session (`pace.usual`); both only stretch a run
    (utility@11 on), and a session given neither plays every run at its set length."""

    started: datetime
    decisions: Sequence[tuple[Action, str | None]] = ()
    # Per round put in play (`rounds()`), whether it was not a stretch (`Logged.eased`); utility@13's mix reads it, and
    # a session given none (or fewer than its rounds) is not mixed.
    eased: Sequence[bool] = ()
    answers: Sequence[tuple[str, bool]] = ()
    seconds: Sequence[float] = ()
    usual: Usual | None = None
    trials: int = 0  # prior canary trial rounds in this sitting (utility@63 on: max 1 per sitting)

    def rounds(self) -> list[str]:
        return [m for a, m in self.decisions if a in (Action.ROUND, Action.CHOICE) and m is not None]

    def since_break(self) -> int:
        n = 0
        for a, m in reversed(self.decisions):
            if a is Action.BREAK:
                break
            n += a is Action.ROUND or (a is Action.CHOICE and m is not None)
        return n

    def since_choice(self) -> int:
        """Rounds since the last choice was offered, or since the start."""
        n = 0
        for a, m in reversed(self.decisions):
            if a is Action.CHOICE:
                break
            n += a is Action.ROUND and m is not None
        return n

    def stretch(self, last: int | None = None) -> float:
        """How many times its set length the run of the latest `last` answers (None: the whole session) plays to."""
        n = len(self.answers) if last is None else min(last, len(self.answers))
        right = [r for _, r in self.answers[len(self.answers) - n :]]
        took = list(self.seconds[len(self.seconds) - n :]) if len(self.seconds) == len(self.answers) else []
        return stretch(right, took, self.usual)

    def breather(self) -> bool:
        """Whether the next round is a breather (utility@13): the session's first, or after `MIX` stretches in a row."""
        played = self.rounds()
        if len(self.eased) != len(played):
            return False
        hard = 0
        for e in reversed(self.eased):
            if e:
                break
            hard += 1
        return not played or hard >= MIX

    def misses(self) -> int:
        n = 0
        for _, right in reversed(self.answers):
            if right:
                break
            n += 1
        return n


@dataclass(frozen=True)
class Weights:
    learning: float = (
        2.0  # 1.0 learnt less than a uniform pick on simulated learners; 2.0 more, at a similar success rate
    )
    information: float = 0.8
    placing: float = 2.0  # information counts this many times more while placing
    reach: float = 0.15  # and this much more per unseen skill the graph would place from the answer
    retention: float = 0.8
    enjoyment: float = 0.3
    frustration: float = 0.6
    repetition: float = 0.8
    diagnostic: float = 0.6
    liked: float = 0.3  # inside enjoyment's scale: a kind liked as much as can be is worth a change of mechanic
    misconception: float = 0.6  # as much as a diagnostic contrast: both are there to tell a cause from a slip
    # a nudge, not a priority: on simulated learners (who know a skill in every form alike) 0.8 cost 0.3 skills learnt
    # of 12.8 and 1.5 cost 0.6, as checks displace practice; 0.3 cost 0.15 and still checks every known skill in time
    transfer: float = 0.3
    # utility@9 on: a bonus for a kind whose skill is open and not yet known, so the next thing to learn comes before
    # one more round of what is known (the owner: "keep increasing all the time they are got right")
    ahead: float = 0.6
    # utility@59 on: a kind the learner has never been given, so one who keeps to a skill is offered others
    novelty: float = 0.8
    # utility@59 on: per first-try miss on this kind among its last `MISS_WINDOW` answers (at most `MISS_CAP`): the frustration
    # guard needed misses in a row, and a first-try miss followed by a right retry never made a row
    kind_misses: float = 0.5


@dataclass(frozen=True)
class Policy:
    name: str = "utility"
    # 2 (0.8.0): choices, ratings and overrides. With none of them (a session snapshotted before, with no choice or
    # rating cadence, and a log with no ratings, picks or overrides) it decides exactly as 1 did, so `REPLAYS` keeps 1.
    # 3 (0.9.0): the Sounds round. Otherwise 2: each version weighs the kinds it had (`OFFERS`), so 1 and 2 are kept.
    # 4 (0.11.0): steps of difficulty. 3 and before lay out the grown-up's number of choices at no step, so they replay.
    # 5 (0.12.0): checking misconceptions. 4 and before give no probe bonus and draw no probe seed, so they replay.
    # 6 (0.13.0): transfer kinds and probes. 5 and before weigh only the practice kinds (`OFFERS`), so they replay.
    # 7 (0.14.0): the first-steps kinds, and kinds opened by success. 6 and before weigh neither (`OFFERS`, `OPENS_FROM`).
    # 8 (0.15.0): Same shape and Shape twins; letter kinds wait on the first words, sound kinds on Capitals too. 7
    # weighs neither new kind and closes no kind for them (`OFFERS`, `WORDS_FROM`).
    # 9 (0.19.0): every right first answer steps a kind up and every miss steps it down (`model.Params.up`, `down`);
    # 8 and before replay with three up and two down (`model.SLOW_STAIR`).
    # 10 (0.21.0): the climb slows in every kind while the learner is missing a share of their recent rounds
    # (`model.Knowledge.up`); 9 replays without it (`model.QUICK_STAIR`). Quick look's steps also set how long its
    # pictures show and how many looks again it allows; that is the template's version 2, not the policy's.
    # 11 (0.27.0): a run going better than usual plays on past its set length, up to twice it (`pace.py`); 10 and
    # before stop every run at its set length, so they replay.
    # 13 (0.30.0): a slow right answer holds its kind's step and a very slow one eases it, against the learner's own
    # times (`model.Knowledge.pace`), and every run mixes in a breather a step below the stairs (`Past.breather`); 12
    # and before read no time and play every round at its stair (`model.CALM_STAIR`). 12 was kept for the days and
    # months change, open at the same time; it landed second, as 15, so no decision was made by 12.
    # 14 (0.31.0): the learning terms come from the session's fit when it has one (`Config.fit`, `learned.py`); with
    # none it decides exactly as 13 did, so 13 still replays.
    # 15 (0.32.0): the days and months kinds (packs/time.toml), which wait on the first words and Missing number
    # (`TIME_WAITS`). 14 and before weigh none of them (`OFFERS`) and are remade on the graph without their skills.
    # 16 (0.33.0): the clock kinds (kinds/clocks.py), which wait as the days and months do, being in the same strand;
    # 15 and before weigh none of them and are remade without their skills.
    # 17 (0.34.0): telling the time in full (kinds/timekeeping.py), the same way: 16 and before weigh none of them and
    # are remade without their skills. And a balance of areas (`AREAS`, `_balance`): 16 and before set nothing aside
    # for it and spread the uniform share over every open kind, so they replay.
    # 18 (0.35.0): halves and quarters (kinds/fractions.py); 17 and before weigh none of them and are remade without
    # their skills, and so without the quarter clock's new edge from a quarter of a shape.
    # 19 (0.36.0): more and fewer, bonds, doubles, odd and even, adding and taking away (kinds/calculation.py), the
    # second Year 1 strand; 18 and before weigh none of them and are remade without their skills.
    # 20 (0.37.0): counting on to 100, in 2s, 5s and 10s, and number words (kinds/counting.py), the third Year 1
    # strand; 19 and before weigh none of them and are remade without their skills.
    # 21 (0.42.0): sound talk, rhyme, counting sounds, reading words and tricky words (kinds/phonics.py), the fourth
    # Year 1 strand; 20 and before weigh none of them and are remade without their skills.
    # 22 (0.44.0): longer and taller, heavier, full and empty, coins and their worth, 3-D shapes and turns
    # (kinds/measures.py), the fifth Year 1 strand; 21 and before weigh none of them and are remade without their skills.
    # 23 (0.44.0): the pathway and old topics mixed in (`pathway.py`, `_pathway`); 22 and before decide without them.
    # 24 (0.47.1): spoken-phoneme kinds (`rounds.DISABLED`) set aside while recordings are prepared; 23 and before
    # replay unchanged. 25 (0.51.0): the pathway's bands are the curriculum bundle's (`pathway.BANDS`); 23 and 24 keep
    # the bands as they were placed by hand (`pathway.LEGACY_BANDS`). 26 (0.53.0): the ten frame, the rekenrek and the
    # number bond (`kinds/structured.py`); 25 and before weigh none of them and replay unchanged. 27 (0.55.0): next to,
    # left and right and hops along a row (`kinds/position.py`); 26 and before weigh none of them. 28 (0.57.0): the tally,
    # the pictograms, tens and ones, the number line and equal groups (`kinds/charts.py`, `kinds/structured.py`); 27 and
    # before weigh none of them and are remade without their skills. 29 (0.58.0): which sign, which is true, the missing
    # number in a sum, and ten more or less (`kinds/equations.py`); 28 and before weigh none of them. 30 (0.62.0): the
    # Letters and Sounds Phase 1 kinds (Which word, Two bits, Blend the sounds and their transfer kinds), and the
    # spoken-sound kinds back on (`SPOKEN`, held aside from 24 to 29 while recordings were prepared); 29 and before
    # weigh none of the new kinds and keep those six set aside. 31 (0.63.0): the rest of Phase 1. 32 (0.65.0): Put in
    # order by length, Sort in two and their transfer kinds (`kinds/sizes.py`). 33 (0.66.0): the rest of Phase 2, Phase 3
    # as skills, letter names and the alphabet; 32 and before weigh none of them.
    # 34 (0.67.0): Find the number (`kinds/choose.py`, hearing a number and finding its numeral), the first kind to assess
    # `maths.numerals.recognise`; 33 and before weigh none of it and, in `needs`, never wait on that skill.
    # 35 (0.68.0): Parts of a book and its transfer kind (`kinds/print_concepts.py`); 34 and before weigh none of them.
    # 36 (0.69.0): Phase 4's cluster and long-word kinds and their transfer kinds (`kinds/phase4.py`); 35 and before
    # weigh none of them.
    # 37 (0.70.0): Spell the word and its transfer kind (`kinds/spelling.py`); 36 and before weigh neither.
    # 38 (0.70.1): a skill whose every kind is closed (later on the pathway, waiting on what is not shown, or held out)
    # is no longer counted as being learnt, so skills stranded that way stop blocking every new topic (`_pathway`); 37
    # and before count it and replay.
    # 39 (0.72.0): a variety override: when no kind to learn is open, the pacing rules that hold new topics back are
    # lifted for the next band (`_variety`); 38 and before keep them and replay.
    # 40 (0.74.0): Match the number, Frames and numbers, How many more and their transfer kinds (`kinds/quantity.py`):
    # `maths.numerals.quantity` and `maths.composition.ten_frames`; 39 and before weigh none of them.
    # 41 (0.75.0): Odd one out by start, Long or short oo and their transfer kinds (`kinds/start_sounds.py`): alliteration
    # and `literacy.gpc.oo_two_sounds`; 40 and before weigh none of them.
    # 42 (0.76.0): Read the er word and its transfer kind (`kinds/er_words.py`): `literacy.gpc.schwa_er`.
    # 43 (0.77.0): Breathy or voiced th and its transfer kind (`kinds/th_sounds.py`): `literacy.gpc.th_voiced_unvoiced`.
    # 44 (0.88.0): Hear a story and answer (`kinds/story_rounds.py`): `language.listening.story`, over `stories-heard.toml`.
    # 45 (0.90.0): the nine kinds built from a story's structured reading (`kinds/story_structure.py`).
    # 46 (0.95.0): four more from it: fill the gap, fix the story, which sentence said it, what happened second or third.
    # 47 (0.96.0): the sum a story's counts make (`story_sum`), credited with the story skill and adding.
    # 48 (0.97.0): the difference between a story's counts (`story_difference`), credited with the story skill and subtracting.
    # 49 (0.98.0): find a country or a continent on a map (`find_country`, `find_continent`), the first kinds of geography.
    # 50 (0.99.0): put seasons or a life cycle in order round a ring (`seasons_ring`, `life_ring`), the first science kinds.
    # 51 (0.100.0): make a tally or a pictogram a count at a time (`make_tally`, `make_pictogram`), the first chart-building kinds.
    # 52 (0.101.0): steer a robot on a grid, make a picture match across a line, mix two paints and predict float or sink (`kinds/robot.py`, `mirror.py`, `paints.py`, `floating.py`), each with a held-out form.
    # 53 (0.101.1): the draw is made by the shared engine (`strata_python.recommend`, `_engine_draw`): the same chances,
    # so a session plays alike, but a different draw for a given key; 52 and before keep their own and replay.
    # 54 (0.102.0): tap a beat, hear which sound is higher or louder and switch on a rhythm (`kinds/beats.py`, `tones.py`, `rhythm.py`), each with a held-out form.
    # 55 (0.103.0): how a character felt, the thing a story never named and what happened right after an event (`story_feelings`, `story_notin`, `story_next`), each credited with the story skill.
    # 56 (0.104.0): the five story kinds held back through 55 (a scene, a cause, a comparison, a sum, a difference) open; 30 to 55 still set them aside (`STORY_HELD_KINDS`), so a replay does not change.
    # 57 (0.105.0): what they did about a problem and how a thing was then and is now (`story_problem_fix`, `story_change`), each credited with the story skill.
    # 58 (0.106.0): the lesson kinds, four round types for each skill the lessons pack teaches (`kinds/lesson_rounds.py`), each crediting the lesson's own skill.
    # 59 (0.106.0): `learning_enough` is gone (a skill sitting at about 55% held every new kind back), a kind that had `KIND_MOST` of the last `KIND_WINDOW` rounds waits while another is open (`kind_full`), and a kind never given has a novelty bonus (`Weights.novelty`) and every `COVER_EVERY`th round is one of them while one is open (`coverage`), and a draw of `taste_chance` is a taste of the lowest closed band (`taste_of_harder`); 58 and before replay.
    # 60 (0.108.0): the story and lesson kinds are not offered while their presentation and levels are reworked (the owner, 2026-12-15: the content is good, the way it is shown and its difficulty are not); 59 and before replay with them.
    # 61 (0.109.0): a kind is a draft or live (`kindstatus`): only the kinds marked live when the session started are chosen (`Config.live`, `draft`); the story and lesson kinds are offered again but are drafts; 60 and before replay as they were.
    # 62 (0.123.0): DB-backed round templates (`template_policy.py`) drive candidates, skills, `transfer_for`, `area`, `scheduling`, and `steps` with `(template_id, target_skill)` candidate/stair keys via `strata_python.recommend`; 1..61 stay strictly frozen for replay.
    # 63 (0.124.0): WIP-capped, easiest-first `trial` canary scheduling (`T1 calibration -> T2 ramp`, max 1 per sitting, never first round, never frustrated, `Attempt.trial=True` BKT isolation); 1..62 stay strictly frozen for replay.
    # 64 (0.136.0): a rushed miss (learners/taps.py) moves a skill's estimate three tenths as far as a considered one (`model.Params.rushed`); 63 and before fold every miss whole, so they replay.
    # 65 (0.145.0): two right in a row before a step up from a two-tile round (`model.Params.two_tile_up`), and the clock's quarters held until the hours are steady at their top step (`template_policy.HOLDS`); 64 and before step up on one, so they replay.
    version: int = 65
    weights: Weights = field(default_factory=Weights)
    tau: float = 0.15  # softmax temperature: lower picks the best more often
    epsilon: float = 0.1  # share of every pick that is uniform over the eligible candidates

    @property
    def id(self) -> str:
        return f"{self.name}@{self.version}"

    @property
    def params(self) -> Params:
        """The learner model's numbers this version folds with: two right in a row to leave a two-tile step from 65, a rushed miss counting less from 64, timing from 13, the calm climb from 10, a
        step on every answer from 9, three up and two down before. Replay and the simulation both fold with them, so
        an older version is remade and scored as it was."""
        if self.version >= TWO_TILES_FROM:
            return Params()
        if self.version >= RUSHED_FROM:
            return Params(**LUCKY_TAP)
        if self.version >= MIX_FROM:
            return Params(**WHOLE_MISS)
        if self.version >= CALM_FROM:
            return Params(**CALM_STAIR)
        return Params(**QUICK_STAIR) if self.version >= QUICK_FROM else Params(**SLOW_STAIR)

    @property
    def shapes(self) -> tuple[RoundShape, ...]:
        """The kinds of round this version weighs, in template order."""
        offered = OFFERS.get(self.id, _ALL)
        return tuple(s for s in SHAPES if s.mode in offered)


# The kinds each version weighs. A new kind changes every decision's candidates and chances, so it comes with a new
# version, and a logged decision is remade against the kinds its own version had.
_ALL = frozenset(s.mode for s in SHAPES)
_ADDED_7 = frozenset(  # the first-steps kinds and their transfer kinds as 0.14.0 added them
    {
        Mode.SAME_PICTURE,
        Mode.SAME_COLOUR,
        Mode.SAME_LETTER,
        Mode.SAME_NUMBER,
        Mode.PICTURE_TWINS,
        Mode.COLOUR_TWINS,
        Mode.LETTER_TWINS,
        Mode.NUMBER_TWINS,
    }
)
_ADDED_8 = frozenset({Mode.SAME_SHAPE, Mode.SHAPE_TWINS})  # 0.15.0
# The first steps from utility@8: what a new learner can play, as they wait on nothing (numbers to five, colours,
# shapes and animals, the owner's list). Same letter and Letter twins left them: letters wait on the first words.
STARTER = (_ADDED_7 | _ADDED_8) - {Mode.SAME_LETTER, Mode.LETTER_TWINS}
TIME_KINDS = frozenset(  # days and months, and their transfer kinds (0.32.0)
    {
        Mode.DAYS,
        Mode.MISSING_DAY,
        Mode.TOMORROW,
        Mode.MONTHS,
        Mode.MISSING_MONTH,
        Mode.FIRST_DAY,
        Mode.DAY_AFTER,
        Mode.TODAY,
        Mode.FIRST_MONTH,
        Mode.MONTH_AFTER,
    }
)
CLOCK_KINDS = frozenset(  # telling the time, and the transfer kinds (0.33.0)
    {Mode.CLOCK_HOURS, Mode.CLOCK_QUARTERS, Mode.CLOCK_FIVES, Mode.READ_HOURS, Mode.READ_QUARTERS, Mode.READ_FIVES}
)
FULL_TIME_KINDS = frozenset(  # setting the clock and the rest of telling the time, with their transfer kinds (0.34.0)
    {
        Mode.SET_HOURS,
        Mode.SET_QUARTERS,
        Mode.SET_FIVES,
        Mode.CLOCK_DIGITS,
        Mode.CLOCK_MINUTES,
        Mode.LATER,
        Mode.HOW_LONG,
        Mode.TIME_FACTS,
        Mode.DAY_PARTS,
        Mode.DAY_ORDER,
        Mode.TWENTY_FOUR,
        Mode.ROMAN_CLOCK,
        Mode.STATION_HOURS,
        Mode.STATION_QUARTERS,
        Mode.STATION_FIVES,
        Mode.DIGITS_FOR_CLOCK,
        Mode.READ_MINUTES,
        Mode.EARLIER,
        Mode.HOW_LONG_DIGITS,
        Mode.FACTS_BACK,
        Mode.DAY_DOING,
        Mode.DAY_FIRST,
        Mode.TWENTY_FOUR_WORDS,
        Mode.ROMAN_NUMBER,
    }
)
FRACTION_KINDS = frozenset(  # halves and quarters, sharing fairly, and their transfer kinds (0.35.0)
    {
        Mode.HALVES,
        Mode.QUARTERS,
        Mode.HALF_OF,
        Mode.QUARTER_OF,
        Mode.FAIR_SHARE,
        Mode.NAME_HALF,
        Mode.NAME_QUARTER,
        Mode.HALF_COUNT,
        Mode.QUARTER_COUNT,
        Mode.SHARE_COUNT,
    }
)
NUMBER_KINDS = frozenset(  # more and fewer, bonds, doubles, odd and even, adding and taking away (0.36.0)
    {
        Mode.MORE_FEWER,
        Mode.BONDS_5,
        Mode.BONDS_10,
        Mode.DOUBLES,
        Mode.ODD_EVEN,
        Mode.ADD,
        Mode.TAKE_AWAY,
        Mode.MORE_OR_SAME,
        Mode.PAIRS_5,
        Mode.PAIRS_10,
        Mode.DOUBLE_WHAT,
        Mode.FIND_EVEN,
        Mode.ADD_MISSING,
        Mode.TAKE_MISSING,
    }
)
COUNTING_KINDS = frozenset(  # counting on to 100, in 2s, 5s and 10s, number words (0.37.0)
    {
        Mode.COUNT_ON,
        Mode.COUNT_STEPS,
        Mode.NUMBER_WORDS,
        Mode.NEXT_NUMBER,
        Mode.COUNT_GROUPS,
        Mode.WORD_TO_NUMBER,
    }
)
PHONICS_KINDS = frozenset(  # sound talk, rhyme, counting sounds, reading words and tricky words (0.42.0)
    {
        Mode.SOUND_TALK,
        Mode.RHYME,
        Mode.COUNT_SOUNDS,
        Mode.READ_WORD,
        Mode.TRICKY_WORDS,
        Mode.ROBOT_TALK,
        Mode.ODD_RHYME,
        Mode.SOUNDS_PICTURE,
        Mode.WORD_FOR_PICTURE,
        Mode.MISSING_WORD,
    }
)
# The Letters and Sounds Phase 1 kinds of 0.59.0 to 0.62.0 (kinds/phonics.py), the first of utility@30: hearing words a
# sound apart, a word in two bits, a word's sounds run together, each with its transfer kind.
PHONICS_STEPS = pathway.PHONICS_MODES
# The rest of Phase 1 (0.63.0, kinds/phonics.py), the first of utility@31: the last and middle sound, the beats in a
# word, changing a sound.
PHASE1_STEPS = pathway.PHASE1_MODES
# The rest of Phase 2 and Phase 3's groups (0.64.0, kinds/phonics.py), the first of utility@32: the sound of a capital
# letter, the double letters read as one sound, the digraph and vowel groups, the letters in a word, x and qu.
SIZES_STEPS = (
    pathway.SIZES_MODES
)  # Put in order by length, Sort in two and their transfer kinds (0.65.0), the first of utility@32
PHASE2_STEPS = pathway.PHASE2_MODES
# Find the number and its transfer kind (0.67.0), the first of utility@34.
FIND_KINDS = frozenset({Mode.FIND_NUMBER, Mode.HEAR_NUMBER})
# Parts of a book and its transfer kind (0.68.0), the first of utility@35.
PRINT_KINDS = frozenset({Mode.BOOK_PARTS, Mode.ROBOT_BOOK})
# Match the number, Frames and numbers, How many more and their transfer kinds (0.74.0), the first of utility@40.
QUANTITY_KINDS = frozenset(
    {Mode.MATCH_NUMBER, Mode.FRAMES_AND_NUMBERS, Mode.HOW_MANY_MORE, Mode.FRAME_FOR_NUMBER, Mode.FRAME_NEEDS}
)
# Odd one out by start, Long or short oo and their transfer kinds (0.75.0), the first of utility@41.
STARTS_KINDS = frozenset({Mode.ODD_START, Mode.OO_SOUND, Mode.SAME_START, Mode.SAME_OO})
# Read the er word and its transfer kind (0.76.0), the first of utility@42.
ER_KINDS = frozenset({Mode.READ_ER, Mode.ER_WORD_FOR_PICTURE})
# Breathy or voiced th and its transfer kind (0.77.0), the first of utility@43.
TH_KINDS = frozenset({Mode.TH_SOUND, Mode.SAME_TH})
# Hear a story and answer and its transfer kind (0.88.0), the first of utility@44.
STORY_KINDS = frozenset({Mode.STORY_ANSWER, Mode.STORY_HEARD})
# The nine kinds built from a story's structured reading (0.90.0), the first of utility@45; they credit the story skill.
STORY_MORE_KINDS = frozenset(
    {
        Mode.STORY_ORDER,
        Mode.STORY_FIRST,
        Mode.STORY_ROUTE,
        Mode.STORY_SCENE,
        Mode.STORY_COUNT,
        Mode.STORY_COMPARE,
        Mode.STORY_WHO,
        Mode.STORY_CAUSE,
        Mode.STORY_TRUEFALSE,
    }
)
# The four text kinds from a story's reading (0.95.0), the first of utility@46; they credit the story skill.
STORY3_KINDS = frozenset({Mode.STORY_GAP, Mode.STORY_FIX, Mode.STORY_CLUE, Mode.STORY_ORDINAL})
# The sum a story's counts make (0.96.0), the first of utility@47; it credits the story skill and adding.
STORY4_KINDS = frozenset({Mode.STORY_SUM})
# The difference between a story's counts (0.97.0), the first of utility@48; it credits the story skill and subtracting.
STORY5_KINDS = frozenset({Mode.STORY_DIFFERENCE})
# Find a country or a continent on a map (0.98.0), the first of utility@49; they credit the geography location skills (each with its held-out word-sort form).
MAP_KINDS = frozenset({Mode.FIND_COUNTRY, Mode.FIND_CONTINENT, Mode.WHICH_COUNTRY, Mode.WHICH_CONTINENT})
# Seasons and life cycles round a ring (0.99.0), the first of utility@50; each with a held-out what-comes-next form.
RING_KINDS = frozenset({Mode.SEASONS_RING, Mode.LIFE_RING, Mode.SEASON_AFTER, Mode.STAGE_AFTER})
# Making a tally and a pictogram (0.100.0), the first of utility@51; their held-out forms are older reading kinds. Not in
# `SKILLS_SINCE`: both skills joined the graph with the chart kinds (utility@28), so a replay keeps them in the graph.
BUILD_KINDS = frozenset({Mode.MAKE_TALLY, Mode.MAKE_PICTOGRAM})
# Try it and see (0.101.0), the first of utility@52: the robot, the mirror, the paints and float or sink, each with a held-out
# form. Their five skills joined the graph with them (`SKILLS_SINCE[52]`).
EXPLORE_KINDS = frozenset(
    {
        Mode.STEER_ROBOT,
        Mode.ROBOT_COMMANDS,
        Mode.ROBOT_ENDS,
        Mode.ROBOT_WHERE,
        Mode.MAKE_MIRROR,
        Mode.MIRROR_SIDE,
        Mode.MIX_COLOURS,
        Mode.MIX_MAKES,
        Mode.PREDICT_FLOAT,
        Mode.WHICH_FLOATS,
    }
)
# How a character felt, what the story never named and what happened next (0.103.0), the first of utility@55; they credit the story skill.
STORY6_KINDS = frozenset({Mode.STORY_FEELINGS, Mode.STORY_NOTIN, Mode.STORY_NEXT})
# What they did about a problem and then and now (0.105.0), the first of utility@57; they credit the story skill.
STORY7_KINDS = frozenset({Mode.STORY_PROBLEM_FIX, Mode.STORY_CHANGE})
# The lesson kinds (0.106.0), the first of utility@58: four per skill the lessons pack teaches, the `new` form held out. A skill the pack
# adds later needs its own version (a kind added to utility@58 would change what it offered), so this set is what the pack held at 58.
LESSON_KINDS = frozenset(Mode(val) for _, val in lessonmodes.members())
# Every kind that plays a story or a lesson: a story told and asked about, or a lesson read. Not offered from utility@60.
STORY_AND_LESSON_KINDS = LESSON_KINDS | frozenset(m for m in Mode if m.value.startswith("story_"))
# The skills whose lesson kinds utility@58 offers, frozen here: a lesson added to the pack makes kinds this version does not offer
# (`OFFERS`), so a pack that has grown needs the next version, which `test_policy_offers_the_lessons_the_pack_held` asks for.
LESSON_SKILLS_AT: dict[int, tuple[str, ...]] = {
    58: (
        "science.biology.animal_food_water",
        "science.biology.common_plants_and_structure",
        "science.biology.explore_senses",
        "science.biology.human_body_and_senses",
        "science.biology.living_dead_never_alive",
        "science.biology.plant_parts",
        "science.biology.plants_need_water_light",
        "science.earth.seasons",
        "science.earth.weather_observation",
        "science.eyfs.contrasting_environments_changes",
        "science.forces.early_push_pull",
        "science.forces.light_and_sound_early",
        "science.materials.name_everyday_materials",
        "science.materials.properties",
    )
}
_LESSON_KINDS_58 = frozenset(
    m
    for m in LESSON_KINDS
    if any(m.value in (lessonmodes.value(k, sk) for k in lessonmodes.KINDS) for sk in LESSON_SKILLS_AT[58])
)
# Music (0.102.0), the first of utility@54: a beat to tap, the higher and the louder sound and a rhythm to copy, each with a
# held-out form. Their four skills joined the graph with them (`SKILLS_SINCE[54]`).
MUSIC_KINDS = frozenset(
    {
        Mode.TAP_BEAT,
        Mode.WHICH_STEADY,
        Mode.HEAR_HIGHER,
        Mode.WHICH_HIGHER,
        Mode.HEAR_LOUDER,
        Mode.WHICH_LOUDER,
        Mode.COPY_RHYTHM,
        Mode.WHICH_RHYTHM,
    }
)
# Spell the word and its transfer kind (0.70.0), the first of utility@37.
SPELL_KINDS = frozenset({Mode.SPELL_WORD, Mode.SPELLED_RIGHT})
# Words with two consonants together and words of two syllables, and their transfer kinds (0.69.0), the first of utility@36.
PHASE4_KINDS = frozenset(
    {
        Mode.READ_CLUSTER,
        Mode.CLUSTER_WORD_FOR_PICTURE,
        Mode.COUNT_CLUSTER_SOUNDS,
        Mode.CLUSTER_SOUNDS_PICTURE,
        Mode.READ_LONG_WORD,
        Mode.LONG_WORD_FOR_PICTURE,
    }
)
STRUCTURED_KINDS = frozenset(  # a ten frame, a rekenrek and a number bond (0.53.0, kinds/structured.py)
    {Mode.TEN_FRAME, Mode.REKENREK, Mode.NUMBER_BOND}
)
MEASURE_KINDS = frozenset(  # measures, money, 3-D shapes and turns (0.44.0)
    {
        Mode.LONGER,
        Mode.HEAVIER,
        Mode.FULLER,
        Mode.FIND_COIN,
        Mode.WORTH_MORE,
        Mode.SHAPES_3D,
        Mode.TURNS,
        Mode.HOW_MANY_CUBES,
        Mode.WHICH_BALANCE,
        Mode.HOW_FULL,
        Mode.NAME_COIN,
        Mode.MORE_PENCE,
        Mode.NAME_SHAPE_3D,
        Mode.NAME_TURN,
    }
)
POSITION_KINDS = frozenset(
    {Mode.NEXT_TO, Mode.LEFT_RIGHT, Mode.HOP, Mode.NAME_PLACE, Mode.TRUE_SENTENCE, Mode.HOP_BACK}
)  # position and direction on a row (0.55.0)
CHART_KINDS = frozenset(
    {
        Mode.TALLY_COUNT,
        Mode.PICTOGRAM_MOST,
        Mode.PICTOGRAM_READ,
        Mode.TENS_ONES,
        Mode.NUMBER_LINE,
        Mode.GROUPS_OF,
        Mode.BLOCKS_FOR_NUMBER,
        Mode.LINE_FOR_NUMBER,
        Mode.GROUPS_SUM,
        Mode.PICTOGRAM_COUNT,
        Mode.TALLY_FOR_NUMBER,
    }
)  # a tally, pictograms, tens and ones, a number line and equal groups (0.57.0)
EQUATION_KINDS = frozenset(
    {
        Mode.SIGN,
        Mode.WHICH_TRUE,
        Mode.SUM_GAP,
        Mode.TEN_MORE,
        Mode.SIGN_WORDS,
        Mode.MAKE_BALANCE,
        Mode.GAP_FILLED,
        Mode.TEN_APART,
        Mode.COUNT_NONE,
        Mode.TWO_PARTS,
        Mode.FIVE_AND,
        Mode.SAME_NUMBER_GROUP,
        Mode.EMPTY_FRAME,
        Mode.WHICH_BOND,
        Mode.FIVE_FRAME,
        Mode.SAME_OR_MORE,
        Mode.WHAT_NEXT,
        Mode.PAY_EXACTLY,
        Mode.MISSING_IN_PATTERN,
        Mode.COINS_TOTAL,
        Mode.OPPOSITE_OF,
        Mode.OPPOSITE_HEARD,
    }
)  # the early number kinds (kinds/early.py), signs, equals, the missing number in a sum, ten more or less (0.58.0)
_TO_57 = _ALL - LESSON_KINDS  # every kind utility@57 weighed
_TO_56 = _TO_57 - STORY7_KINDS  # every kind utility@55 and 56 weighed
_TO_54 = _TO_56 - STORY6_KINDS  # every kind utility@54 weighed
_TO_53 = _TO_54 - MUSIC_KINDS  # every kind utility@52 and 53 weighed
_TO_51 = _TO_53 - EXPLORE_KINDS  # every kind utility@51 weighed
_TO_50 = _TO_51 - BUILD_KINDS  # every kind utility@50 weighed
_TO_49 = _TO_50 - RING_KINDS  # every kind utility@49 weighed
_TO_48 = _TO_49 - MAP_KINDS  # every kind utility@48 weighed
_TO_47 = _TO_48 - STORY5_KINDS  # every kind utility@47 weighed
_TO_46 = _TO_47 - STORY4_KINDS  # every kind utility@46 weighed
_TO_45 = _TO_46 - STORY3_KINDS  # every kind utility@45 weighed
_TO_44 = _TO_45 - STORY_MORE_KINDS  # every kind utility@44 weighed
_TO_43 = _TO_44 - STORY_KINDS  # every kind utility@43 weighed
_TO_42 = _TO_43 - TH_KINDS  # every kind utility@42 weighed
_TO_41 = _TO_42 - ER_KINDS  # every kind utility@41 weighed
_TO_40 = _TO_41 - STARTS_KINDS  # every kind utility@40 weighed
_TO_39 = _TO_40 - QUANTITY_KINDS  # every kind utility@37 to @39 weighed
_TO_36 = _TO_39 - SPELL_KINDS  # every kind utility@36 weighed
_TO_35 = _TO_36 - PHASE4_KINDS  # every kind utility@35 weighed
_TO_34 = _TO_35 - PRINT_KINDS  # every kind utility@34 weighed
_TO_33 = _TO_34 - FIND_KINDS  # every kind utility@33 weighed
_TO_32 = _TO_33 - PHASE2_STEPS  # every kind utility@32 weighed
_TO_31 = _TO_32 - SIZES_STEPS  # every kind utility@31 weighed
_TO_30 = _TO_31 - PHASE1_STEPS  # every kind utility@30 weighed
_TO_29 = _TO_30 - PHONICS_STEPS  # every kind utility@29 weighed
_TO_28 = _TO_29 - EQUATION_KINDS  # every kind utility@28 weighed
_TO_27 = _TO_28 - CHART_KINDS  # every kind utility@27 weighed
_TO_26 = _TO_27 - POSITION_KINDS  # every kind utility@26 weighed
_TO_25 = _TO_26 - STRUCTURED_KINDS  # every kind utility@25 weighed: the ten frame, rekenrek and bond kinds came at 26
_TO_21 = _TO_26 - MEASURE_KINDS  # every kind utility@21 weighed
_TO_20 = _TO_21 - PHONICS_KINDS  # every kind utility@20 weighed
_TO_19 = _TO_20 - COUNTING_KINDS  # every kind utility@19 weighed
_TO_18 = _TO_19 - NUMBER_KINDS  # every kind utility@18 weighed
_TO_17 = _TO_18 - FRACTION_KINDS  # every kind utility@17 weighed
_TO_16 = _TO_17 - FULL_TIME_KINDS  # every kind utility@16 weighed
_TO_15 = _TO_16 - CLOCK_KINDS  # every kind utility@15 weighed
_TO_14 = _TO_15 - TIME_KINDS  # every kind utility@8 to utility@14 weighed (no 12)
_BEFORE_STARTER = _TO_14 - _ADDED_7 - _ADDED_8
_PRACTICE = _BEFORE_STARTER - set(rounds.HELD_OUT)
_BEFORE_SOUNDS = _PRACTICE - {Mode.SOUNDS}
OFFERS: dict[str, frozenset[Mode]] = {
    "utility@1": _BEFORE_SOUNDS,
    "utility@2": _BEFORE_SOUNDS,
    "utility@3": _PRACTICE,
    "utility@4": _PRACTICE,
    "utility@5": _PRACTICE,
    "utility@6": _BEFORE_STARTER,
    "utility@7": _TO_14 - _ADDED_8,
    "utility@8": _TO_14,
    "utility@9": _TO_14,
    "utility@10": _TO_14,
    "utility@11": _TO_14,
    "utility@13": _TO_14,
    "utility@14": _TO_14,
    "utility@15": _TO_15,
    "utility@16": _TO_16,
    "utility@17": _TO_17,
    "utility@18": _TO_18,
    "utility@19": _TO_19,
    "utility@20": _TO_20,
    "utility@21": _TO_21,
    "utility@22": _TO_25,
    "utility@23": _TO_25,
    "utility@24": _TO_25,
    "utility@25": _TO_25,
    "utility@26": _TO_26,
    "utility@27": _TO_27,
    "utility@28": _TO_28,
    "utility@29": _TO_29,
    "utility@30": _TO_30,
    "utility@31": _TO_31,
    "utility@32": _TO_32,
    "utility@33": _TO_33,
    "utility@34": _TO_34,
    "utility@35": _TO_35,
    "utility@36": _TO_36,
    "utility@37": _TO_39,
    "utility@38": _TO_39,
    "utility@39": _TO_39,
    "utility@40": _TO_40,
    "utility@41": _TO_41,
    "utility@42": _TO_42,
    "utility@43": _TO_43,
    "utility@44": _TO_44,
    "utility@45": _TO_45,
    "utility@46": _TO_46,
    "utility@47": _TO_47,
    "utility@48": _TO_48,
    "utility@49": _TO_49,
    "utility@50": _TO_50,
    "utility@51": _TO_51,
    "utility@52": _TO_53,
    "utility@53": _TO_53,
    "utility@54": _TO_54,
    "utility@55": _TO_56,
    "utility@56": _TO_56,
    "utility@57": _TO_57,
    "utility@58": _ALL - (LESSON_KINDS - _LESSON_KINDS_58),
    "utility@59": _ALL,
    "utility@60": _ALL - STORY_AND_LESSON_KINDS,
    "utility@61": _ALL,
}
ENGINE_FROM = 53  # the first version whose draw is the shared engine's
STEPS_FROM = 4  # the first version that chooses a step of difficulty
PROBES_FROM = 5  # the first version that checks misconceptions
TRANSFER_FROM = 6  # the first version that checks transfer
OPENS_FROM = 7  # the first version that opens kinds by success
WORDS_FROM = 8  # the first version that keeps letters until the first words are shown
QUICK_FROM = 9  # the first version whose stairs move on every first answer
CALM_FROM = 10  # the first version whose stairs climb more slowly while the learner is struggling anywhere
LONGER_FROM = 11  # the first version that plays a run going well past its set length
RUSHED_FROM = 64  # the first version whose estimates move less on a rushed miss (`model.Params.rushed`)
TWO_TILES_FROM = 65  # the first version that asks two right in a row to leave a two-tile step
MIX_FROM = 13  # the first version that reads answer times on the stairs and mixes breathers into a run
LEARNED_FROM = 14  # the first version that weighs the learning terms by a fit, when the session has one
TIME_FROM = 15  # the first version with the days and months kinds
CLOCKS_FROM = 16  # the first version with the clock kinds
FULL_TIME_FROM = 17  # the first version with telling the time in full
BALANCE_FROM = 17  # the first version that balances areas and spaces new skills out (`_balance`)
FRACTIONS_FROM = 18  # the first version with halves and quarters
# The kinds that say a blend (`flashtap.blend`: sounds run together, one clip a word) wait for those clips as well as the
# sounds: without one a blend is described as "a sound" and the answer is not heard (from utility@30).
BLENDS = frozenset({Mode.BLEND_CONTINUOUS, Mode.ROBOT_BLEND, Mode.ONSET_RIME, Mode.ROBOT_BITS})


def _unvoiced(config: Config, mode: Mode) -> bool:
    """Does a line `mode` says have no clip yet? Every kind waits for the sounds (a plain `/b/`); the blend kinds for
    the blends too (`/k.æ.t@70/`)."""
    return any(mode in BLENDS or "@" not in line for line in config.unvoiced)


# The kinds whose rounds say a sound where a word it is heard in could stand for the answer (`Config.unvoiced`,
# utility@23): a word's sounds one after another, and Same first sound's sound (0.44.0), whose example word may be the
# picture to find.
SAYS_SOUNDS = frozenset(
    {
        Mode.SOUND_TALK,
        Mode.ONSET_RIME,
        Mode.BLEND_CONTINUOUS,
        Mode.ROBOT_TALK,
        Mode.ROBOT_BITS,
        Mode.ROBOT_BLEND,
        Mode.SAME_SOUND,
        Mode.SOUND_POSITION,
        Mode.CHANGE_SOUND,
        Mode.ROBOT_END,
        Mode.ROBOT_CHANGE,
        Mode.CAPITAL_SOUND,
        Mode.DOUBLE_LETTERS,
        Mode.ROBOT_CAPITAL,
        Mode.DIGRAPH_SOUNDS,
        Mode.LONG_VOWEL_SOUNDS,
        Mode.R_VOWEL_SOUNDS,
        Mode.DIPHTHONG_SOUNDS,
        Mode.CENTRING_SOUNDS,
        Mode.TWO_SOUNDS_LETTERS,
        Mode.ROBOT_DIGRAPH,
        Mode.ROBOT_VOWEL_LETTERS,
        Mode.ROBOT_R_LETTERS,
        Mode.ROBOT_DIPHTHONG,
        Mode.ROBOT_CENTRING,
        Mode.ROBOT_TWO_SOUNDS,
    }
)
# The five story kinds held back through utility@55 (a scene, a cause, a comparison, a sum, a difference): their stories now
# exist, and utility@56 opens them (0.104.0). Older versions still set them aside, so a replay does not change.
STORY_HELD_KINDS = frozenset(
    {Mode.STORY_SCENE, Mode.STORY_COMPARE, Mode.STORY_CAUSE, Mode.STORY_SUM, Mode.STORY_DIFFERENCE}
)
OPENS_HELD_FROM = 56
PATH_FROM = 23  # the first version that follows the pathway and mixes known topics in (`pathway.py`, `_pathway`)
LIVE_FROM = 61  # the first version that sets a kind not in `Config.live` aside as a draft
DISABLED_FROM = 24  # the first version that sets `rounds.DISABLED` aside (never opened by the fallback)
SPOKEN_FROM = 30  # the first version that plays the spoken-sound kinds, once the phoneme_audio recordings are in use
# The kinds utility@24 to @29 set aside while recordings were prepared (`rounds.DISABLED` then); from 30 the set is
# `rounds.DISABLED`, empty now.
SPOKEN = frozenset(
    {
        Mode.SOUNDS,
        Mode.SOUND_TALK,
        Mode.ROBOT_TALK,
        Mode.SAME_SOUND,
        Mode.COUNT_SOUNDS,
        Mode.SOUNDS_PICTURE,
    }
)

# The areas a run is balanced over (utility@17): a skill's area is the first of these its id starts with.
AREAS: tuple[tuple[str, str], ...] = (
    ("maths.time", "time"),
    ("maths.geometry", "shapes"),
    ("maths.", "number"),
    ("literacy.", "letters and sounds"),
    ("language.", "words"),
)
AREA_WINDOW = 6  # the last rounds an area's share is counted over
AREA_MOST = 2  # rounds of one area in that window after which another area goes first: a third
NEW_GAP = 3  # rounds after a new skill is introduced before another one is
NEW_UNTIL = 3  # a skill is new to a learner until they have answered this many rounds of it
# utility@23: how many skills may be in the learning at once (answered and not yet shown) before no other is introduced,
# and how many of the last rounds may be on skills not yet shown before the next is on one they know: two of three, so
# a run is at least a third what they can already do (the owner: old topics "mixed in ... dont go full on"). On 60
# simulated learners over 6 sessions, skills learnt: 3.3 under utility@22, 2.3 with the bands alone, 1.9 with them and
# one round in three known, 1.3 with one in two; the bands are the owner's ask and the mix is kept to a third.
LEARNING_MOST = 3
# utility@38: a skill answered but not shown whose every kind is set aside as closed (a later band, waiting on a skill not
# shown, held out) cannot be finished, so it is not "being learnt": counted, it blocks every new topic for good (the
# learner stuck on the same few known kinds, 2026-12-09, with five such skills, one waiting on a topic the rule blocked).
STRANDED_FROM = 38
# utility@39: the owner (2026-12-09): "an overriding variety rule which always allows new ones to be shown instead of
# those seen too much too recently". When no kind to learn is available (each is closed, or held back only by the
# pacing: `learning_enough`, or a band one past the furthest reached) the pacing is lifted for those kinds, so the same
# few known kinds are not all there is. What a learner must have shown first (`not_yet`, `prerequisite_gap`), the
# frustration guard and held-out kinds stay.
VARIETY_FROM = 39
LEARNING = (Why.INTRODUCE, Why.PRACTISE, Why.PLACEMENT)
PACING = frozenset({SetAside.LEARNING_ENOUGH, SetAside.LATER})
CLOSED = frozenset(
    {
        SetAside.LATER,
        SetAside.NOT_YET,
        SetAside.HELD_OUT,
        SetAside.PREREQUISITE,
        SetAside.UNVOICED,
        SetAside.DISABLED,
        SetAside.DRAFT,
    }
)
FAMILIAR_WINDOW = 3
FAMILIAR_AFTER = 2
# utility@59 (the owner, 2026-12-15, after "Same first sound" took 29 of 52 rounds): `learning_enough` is gone (a skill
# sitting at 55% counted as being learnt and held every new kind back; the familiar mix still keeps the run comfortable);
# a kind that had `KIND_MOST` of the last `KIND_WINDOW` rounds waits while another is open;
# a kind the learner has never been given gets `Weights.novelty`, and every `COVER_EVERY`th round of a run is one of those
# (`_coverage`) while one is open, whatever `learning_enough`, the area or the cap say: the owner wants every kind of an
# open band seen.
MIX2_FROM = 59
KIND_WINDOW = 6
KIND_MOST = 2
COVER_EVERY = 4
MISS_WINDOW = 8
MISS_CAP = 4
HARD_MISSES = 4  # from utility@59 only this many misses in a row set a kind aside (before: `GUARDED`)
# utility@59 (the owner, 2026-12-15): "allow small amounts of higher-band material ... the results should act as a score,
# used as the probability of showing more of the harder material". A round in `STRETCH_MIN` to `STRETCH_MAX` of draws is
# a taste of the lowest band not yet open (set aside `later_on_path`: its prerequisites shown, its band not reached); the
# chance is the share of the learner's answers on such kinds that were right, with one right and one wrong in hand.
STRETCH_MIN = 0.05
STRETCH_MAX = 0.25


def area(skill: str) -> str:
    """The area a skill belongs to, for the balance of a run (utility@17)."""
    return next((name for prefix, name in AREAS if skill.startswith(prefix)), skill.split(".", 1)[0])


_AREA_OF: dict[Mode, str] = {s.mode: area(s.primary) for s in SHAPES}


def _balance(cands: list[Candidate], played: Sequence[Mode], k: Knowledge) -> list[Candidate]:
    """utility@17's balance: an open candidate whose area had `AREA_MOST` of the last `AREA_WINDOW` rounds is set aside
    while another area has one open; a new skill waits while one introduced in the last `NEW_GAP` rounds is still new.
    Each is applied only when something stays open after it, so the set-asides never leave a learner without a round."""
    if not cands:
        return cands
    recent = [_AREA_OF[m] for m in played[-AREA_WINDOW:]]
    full = {a for a in set(recent) if recent.count(a) >= AREA_MOST}

    def aside(c: Candidate, why: SetAside) -> Candidate:
        return c.model_copy(update={"set_aside": why})

    open_ = [c for c in cands if c.set_aside is None]
    if full and any(_AREA_OF[Mode(c.mode)] not in full for c in open_):
        cands = [
            aside(c, SetAside.AREA_FULL) if c.set_aside is None and _AREA_OF[Mode(c.mode)] in full else c for c in cands
        ]
    new = (Why.INTRODUCE, Why.PLACEMENT)
    still_new = any(k.state(next(s for s in SHAPES if s.mode == m).primary).own < NEW_UNTIL for m in played[-NEW_GAP:])
    open_ = [c for c in cands if c.set_aside is None]
    if still_new and any(c.action not in new for c in open_) and k.counted >= PLACING:
        cands = [aside(c, SetAside.NEW_LATELY) if c.set_aside is None and c.action in new else c for c in cands]
    return cands


def _masked(c: Candidate, config: Config, misses: int) -> bool:
    """Whether a `later_on_path` candidate would also have been set aside for a reason `_candidate` checks after it: its
    sounds not yet voiced, or the frustration guard (`GUARDED` misses in a row and a chance of a right answer under 0.6)."""
    m = Mode(c.mode)
    return (m in SAYS_SOUNDS and _unvoiced(config, m)) or (misses >= GUARDED and c.p_right < 0.6)


def _variety(
    cands: list[Candidate], band: int, version: int, config: Config, misses: int
) -> tuple[list[Candidate], frozenset[Mode]]:
    """utility@39's override: with no kind to learn open, lift the pacing set-asides (`PACING`) on kinds to learn, and on
    a later band only the one next after the furthest reached. Returns the candidates and the kinds it opened."""
    if not any(c.set_aside is None for c in cands):
        return cands, frozenset()
    # A kind to learn that is open, or only waiting a round (just played, an area's share, a mix of known rounds), is
    # something new to come: only when each is closed or held back by the pacing does the override lift the pacing.
    if any(c.action in LEARNING and c.set_aside not in CLOSED | PACING for c in cands):
        return cands, frozenset()
    bands = pathway.band_of(version)
    freed = {
        Mode(c.mode)
        for c in cands
        if c.set_aside in PACING
        and c.action in LEARNING
        and (
            c.set_aside is not SetAside.LATER
            or (bands.get(Mode(c.mode), 0) <= band + 1 and not _masked(c, config, misses))
        )
    }
    return [c.model_copy(update={"set_aside": None}) if Mode(c.mode) in freed else c for c in cands], frozenset(freed)


def _kinds(cands: list[Candidate], played: Sequence[Mode], k: Knowledge) -> list[Candidate]:
    """utility@59's cap: an open candidate whose kind had `KIND_MOST` of the last `KIND_WINDOW` rounds is set aside while
    another kind is open, so a run is never mostly one kind when anything else can be played."""
    if k.counted < PLACING:
        return cands  # not while placing a new learner, who knows nothing yet
    recent = played[-KIND_WINDOW:]
    full = {m for m in set(recent) if recent.count(m) >= KIND_MOST}
    open_ = [c for c in cands if c.set_aside is None]
    if full and any(Mode(c.mode) not in full for c in open_):
        return [
            c.model_copy(update={"set_aside": SetAside.KIND_FULL})
            if c.set_aside is None and Mode(c.mode) in full
            else c
            for c in cands
        ]
    return cands


_COVERABLE = SOFT | {None}


def taste_chance(k: Knowledge, band: int, version: int) -> float:
    """utility@59: the chance a round is a taste of a harder band: `STRETCH_MIN` to `STRETCH_MAX` by the share right of
    the learner's answers on kinds above the band they have reached (a right and a wrong one in hand)."""
    above = {SHAPE[m].primary for m, b in pathway.band_of(version).items() if b > band and m in SHAPE}
    own = sum(k.state(s).own for s in above)
    right = sum(k.state(s).right for s in above)
    score = (right + 1) / (own + 2)
    return STRETCH_MIN + (STRETCH_MAX - STRETCH_MIN) * score


def _taste(
    cands: list[Candidate], band: int, k: Knowledge, version: int, key: str, misses: int, config: Config
) -> tuple[list[Candidate], frozenset[Mode]]:
    """utility@59: on the draw `taste_chance` sets, the kinds of the lowest closed band (`later_on_path`, never given
    first) are lifted and every other open kind waits (`taste_turn`); not while the guard on misses holds."""
    if (
        k.counted < PLACING
        or misses >= GUARDED
        or random.Random(f"{key}:taste").random() >= taste_chance(k, band, version)
    ):
        return cands, frozenset()
    later = [
        c for c in cands if c.set_aside is SetAside.LATER and c.mode not in k.stairs and not _masked(c, config, misses)
    ]
    if not later:
        return cands, frozenset()
    low = min(pathway.band_of(version)[Mode(c.mode)] for c in later)
    lift = {Mode(c.mode) for c in later if pathway.band_of(version)[Mode(c.mode)] == low}
    out = [
        c.model_copy(update={"set_aside": None})
        if Mode(c.mode) in lift
        else c.model_copy(update={"set_aside": SetAside.STRETCH_OTHER})
        if c.set_aside is None
        else c
        for c in cands
    ]
    return out, frozenset(lift)


def _coverage(cands: list[Candidate], played: Sequence[Mode], k: Knowledge) -> list[Candidate]:
    """utility@59: every `COVER_EVERY`th round of a run, a kind the learner has never been given comes first when one is
    open or held back only by a soft set-aside (`learning_enough`, the area, the cap, a familiar one due): those are
    lifted and every other open kind waits (`coverage`). A kind closed for a reason that stays (its prerequisite,
    its band, the frustration guard, held out, disabled) is left as it is."""
    if len(played) % COVER_EVERY != COVER_EVERY - 1 or k.counted < PLACING:
        return cands
    unseen = [c for c in cands if c.mode not in k.stairs and c.set_aside in _COVERABLE]
    if not unseen:
        return cands
    ids = {id(c) for c in unseen}
    return [
        c.model_copy(update={"set_aside": None})
        if id(c) in ids and c.set_aside is not None
        else c.model_copy(update={"set_aside": SetAside.COVERAGE})
        if c.set_aside is None and id(c) not in ids
        else c
        for c in cands
    ]


def _pathway(cands: list[Candidate], played: Sequence[Mode], k: Knowledge, version: int) -> list[Candidate]:
    """utility@23's mix: while `LEARNING_MOST` skills are being learnt no other is introduced, and after
    `FAMILIAR_AFTER` of the last `FAMILIAR_WINDOW` rounds on skills not yet shown the next is on one they know. Each is
    applied only when something stays open after it, and not while placing a new learner, who knows nothing yet."""
    if not cands or k.counted < PLACING:
        return cands

    def aside(c: Candidate, why: SetAside) -> Candidate:
        return c.model_copy(update={"set_aside": why})

    new = (Why.INTRODUCE, Why.PLACEMENT)
    # `maths.numerals.recognise` is taught only from utility@34 (Find the number): an older decision, remade, never counted it
    taught = TAUGHT if version >= pathway.FIND_FROM else TAUGHT - UNASSESSED_BEFORE_34
    closed = {c.skill for c in cands if c.skill in taught and c.set_aside in CLOSED}
    open_skills = {c.skill for c in cands if c.set_aside not in CLOSED}
    stranded = closed - open_skills if version >= STRANDED_FROM else set[str]()
    learning = sum(1 for s in taught if k.state(s).own and not _shown(k, s) and s not in stranded)
    open_ = [c for c in cands if c.set_aside is None]
    if version < MIX2_FROM and learning >= LEARNING_MOST and any(c.action not in new for c in open_):
        cands = [aside(c, SetAside.LEARNING_ENOUGH) if c.set_aside is None and c.action in new else c for c in cands]
    stretching = sum(not _shown(k, SHAPE[m].primary) for m in played[-FAMILIAR_WINDOW:])
    open_ = [c for c in cands if c.set_aside is None]
    if stretching >= FAMILIAR_AFTER and any(_shown(k, c.skill) for c in open_):
        cands = [
            aside(c, SetAside.FAMILIAR_DUE) if c.set_aside is None and not _shown(k, c.skill) else c for c in cands
        ]
    return cands


# Skills that joined the graph with a version: an older decision is remade on the graph without them (replay.py), as
# it was made: `Graph.without` closes the graph again with no chain through them, so a skill that joined between two
# older ones (a quarter of a shape, between Shapes and the clock's quarters) takes its link with it.
# utility@29 is the first to assess four skills that were already in the graph (zero, two parts, five and some more, the
# same number however it is laid out): they sit on chains that utility@28 followed (part_whole leads to the bonds), so
# they are not "since 29". A replay of an older decision keeps them in the graph and, in `needs`, never waits on them.
UNASSESSED_BEFORE_29 = frozenset(
    {
        "maths.numerals.zero",
        "maths.composition.part_whole",
        "maths.subitising.conceptual",
        "maths.cardinality.conservation",
    }
)
# utility@34 is the first to assess `maths.numerals.recognise`, already in the graph with the numeral misconceptions: it
# is not "since 34". It is also never waited on (`needs`): the graph puts it before Counting and the structured kinds,
# and waiting on it would move the order of the first steps the owner set (Same number, then Counting) for every learner,
# so Find the number is a skill shown beside them and a later change to that order is a decision for the owner.
UNASSESSED_BEFORE_34 = frozenset({"maths.numerals.recognise"})
NOT_WAITED_ON = UNASSESSED_BEFORE_34
_TAUGHT_BEFORE_58 = frozenset(sh.primary for sh in SHAPES if sh.mode not in LESSON_KINDS)
SKILLS_SINCE: dict[int, frozenset[str]] = {
    v: frozenset(
        s.primary
        for s in SHAPES
        if s.mode in added
        and (v != 29 or s.primary not in UNASSESSED_BEFORE_29)
        and (v != 34 or s.primary not in UNASSESSED_BEFORE_34)
        and (
            v != 58 or s.primary not in _TAUGHT_BEFORE_58
        )  # a lesson on a skill another kind already assessed adds none
    )
    for v, added in (
        (7, _ADDED_7),
        (8, _ADDED_8),
        (15, TIME_KINDS),
        (16, CLOCK_KINDS),
        (17, FULL_TIME_KINDS),
        (18, FRACTION_KINDS),
        (19, NUMBER_KINDS),
        (20, COUNTING_KINDS),
        (21, PHONICS_KINDS),
        (22, MEASURE_KINDS),
        (27, POSITION_KINDS),
        (28, CHART_KINDS),
        (29, EQUATION_KINDS),
        (30, PHONICS_STEPS),
        (31, PHASE1_STEPS),
        (32, SIZES_STEPS),
        (33, PHASE2_STEPS),
        (34, FIND_KINDS),
        (35, PRINT_KINDS),
        (36, PHASE4_KINDS),
        (37, SPELL_KINDS),
        (40, QUANTITY_KINDS),
        (41, STARTS_KINDS),
        (42, ER_KINDS),
        (43, TH_KINDS),
        (44, STORY_KINDS),
        (49, MAP_KINDS),
        (50, RING_KINDS),
        (52, EXPLORE_KINDS),
        (54, MUSIC_KINDS),
        (58, LESSON_KINDS),
    )
}
# Every first-steps skill (joined with utility@7 and @8): what a decision before the first steps is remade without,
# beside the later ones.
STARTER_SKILLS = SKILLS_SINCE[7] | SKILLS_SINCE[8]


def later_skills(version: int) -> frozenset[str]:
    """The skills that joined the graph after policy `version`: a decision it made is remade without them."""
    return frozenset[str]().union(*(skills for v, skills in SKILLS_SINCE.items() if version < v))


# The skills a practice kind is written to assess: the ones a learner can show, and so the only ones a kind waits on
# (a skill no practice kind teaches, such as reading a numeral, could never be shown and would close a kind for good).
# A lesson kind is not counted (0.106.0): lessons are an addition to the pathway, never something an older kind waits on, so adding
# one cannot close a kind a learner could play before.
TAUGHT = frozenset(s.primary for s in SHAPES if s.mode not in rounds.HELD_OUT and s.mode not in LESSON_KINDS)
# What every letter kind waits on from utility@8 (§13 "progress when mastery evidence ... is sufficient"): the first
# words, each a practice kind's primary: animals and other things named (Matching), colours, shapes and counting to a
# few. The owner found letter rounds ("What starts with the letter H?") came too soon after Same letter and Same
# picture; letters are not a prerequisite of these in any source, so this is the scheduler's order, not a graph edge
# (an edge would also move the estimates, `Knowledge._spread`).
FIRST_WORDS = frozenset(
    {
        "language.vocabulary.receptive",
        "language.vocabulary.colours",
        "maths.geometry.name_2d",
        "maths.counting.objects",
    }
)
# And what every sound kind waits on too (a phoneme or a letter's sound, Sounds, Listen, Sort by sound, Letters):
# the letters themselves, matched small to capital, so sounds come after letters and never with them.
LETTERS_KNOWN = frozenset({"literacy.letters.case_match"})
_SOUND_STRANDS = ("literacy.gpc.", "literacy.phonemic.")
# What every days and months kind waits on from utility@15 (0.32.0): the first words, since a day or month is a word
# heard and seen, and the number after and before another (Missing number), the same idea as the day after. No source
# puts these before the days of the week, so, like `FIRST_WORDS`, this is the scheduler's order and not an edge.
TIME_WAITS = FIRST_WORDS | {"maths.verbal_count.one_more"}
_TIME_STRAND = "maths.time."
# What a ten frame, a rekenrek or a number bond waits on from utility@26: the numerals to five (Same number), so the
# first rounds stay the first steps and a structure comes once a learner knows the numerals it shows (the scheduler's
# order, not a graph edge, as the first words are).
STRUCTURED_FROM = 26
STRUCTURED_WAITS = frozenset({"maths.numerals.recognise"})
# From utility@28 a chart or place-value kind waits the same way: its tiles are numerals, so the numerals to five come
# first (`NUMERALS_SHOWN`); Which has the most, whose tiles are rows' names and whose question is a comparison, waits on comparing groups.
CHARTS_FROM = pathway.CHARTS_FROM
# The numerals are "Same number"'s skill: `maths.numerals.recognise` is no practice kind's primary, so `needs` would
# drop it as untaught and the wait would close nothing (utility@26's `STRUCTURED_WAITS` has that flaw, kept for replay).
NUMERALS_SHOWN = frozenset({"maths.numerals.same"})
CHART_WAITS: dict[Mode, frozenset[str]] = {
    m: NUMERALS_SHOWN if m is not Mode.PICTOGRAM_MOST else frozenset({"maths.comparison.more_fewer"})
    for m in CHART_KINDS
    if m not in rounds.HELD_OUT
}

# From utility@51 a chart the learner builds waits on the numerals as the chart kinds do: its tiles are counts, and a
# learner who cannot yet read a numeral cannot be asked to make one (`NUMERALS_SHOWN`).
BUILD_FROM = pathway.BUILD_FROM
BUILD_WAITS: dict[Mode, frozenset[str]] = dict.fromkeys(BUILD_KINDS, NUMERALS_SHOWN)

# From utility@29 a number sentence kind waits on what it builds on: Which sign on comparing groups, Which is true and
# the missing number on adding, Ten more or less on the numerals (the research's edges place the rest). Only skills a
# practice kind has as its primary count (`needs` drops the rest as untaught).
EQUATIONS_FROM = pathway.EQUATIONS_FROM
EQUATION_WAITS: dict[Mode, frozenset[str]] = {
    Mode.SIGN: frozenset({"maths.comparison.more_fewer"}),
    Mode.WHICH_TRUE: frozenset({"maths.calculation.add"}),
    Mode.SUM_GAP: frozenset({"maths.calculation.add"}),
    Mode.TEN_MORE: NUMERALS_SHOWN,
    Mode.COUNT_NONE: NUMERALS_SHOWN,
    Mode.TWO_PARTS: NUMERALS_SHOWN,
    Mode.FIVE_AND: NUMERALS_SHOWN,
    Mode.PAY_EXACTLY: frozenset({"maths.money.coins"}),
    Mode.OPPOSITE_OF: frozenset({"language.vocabulary.receptive"}),
}

TEMPLATES_FROM = template_policy.TEMPLATES_FROM
TRIALS_FROM = template_policy.TRIALS_FROM
POLICY = Policy()
POLICY_VERSION = POLICY.version
REPLAYS = frozenset(OFFERS) | {
    f"utility@{TEMPLATES_FROM}",
    f"utility@{TRIALS_FROM}",
    f"utility@{RUSHED_FROM}",
    f"utility@{TWO_TILES_FROM}",
}  # logged policies the current code remakes exactly


def kept(policy_id: str) -> Policy:
    """The policy a logged decision was made by, remade by the current code (`policy_id` is one of `REPLAYS`)."""
    return Policy(version=int(policy_id.rsplit("@", 1)[1]))


def entropy(p: float) -> float:
    """Binary entropy in bits: 1 at an even chance, 0 when the answer is certain."""
    if p <= 0 or p >= 1:
        return 0.0
    return -(p * math.log2(p) + (1 - p) * math.log2(1 - p))


def decide(
    k: Knowledge,
    past: Past,
    config: Config,
    key: str,
    now: datetime,
    policy: Policy = POLICY,
    likes: Mapping[str, float] | None = None,
    seen: dict[str, dict[str, float]] | None = None,
    *,
    templates: Mapping[str, "RuntimeTemplate"] | None = None,
    taste: bool = True,
) -> Choice:
    """The next decision for a session. `key` seeds the draw (the session id and the decision's number), so the same
    knowledge, session, config, key, time and `likes` (each kind's preference) always give the same decision.
    `seen`, when given, is filled with every candidate's features (`features.py`), for a fit; it changes nothing.
    From `utility@62`, reads DB template metadata (`templates`, or fallback catalog when None) via `template_policy`.
    `taste` False (the night job) never gives the turn to a harder band: that is for one round, not a whole set."""
    if policy.version >= TEMPLATES_FROM:
        from flashtap.templates.native_body import load_active_runtime_templates

        catalog = templates if templates is not None else load_active_runtime_templates()
        return template_policy.decide_from_templates(
            k, past, config, key, now, policy, catalog, likes=likes, seen=seen, taste=taste
        )
    played = [Mode(m) for m in past.rounds() if m in _MODE_VALUES_P]
    since = past.since_break()
    # Each run's length: its set length, or more while it is going better than usual (pace.py, utility@11 on). Worked
    # out only once a run reaches its set length, and again before each round after, so a run that turns stops there.
    longer = policy.version >= LONGER_FROM
    rounds_cap = config.max_rounds
    if longer and len(played) >= rounds_cap:
        rounds_cap = length(rounds_cap, past.stretch())
    break_at = config.break_every
    if longer and break_at and since >= break_at:
        break_at = length(break_at, past.stretch(since))
    longer_now = longer and (
        len(played) >= config.max_rounds or bool(config.break_every and since >= config.break_every)
    )
    if len(played) >= rounds_cap:
        why = [Why.CAP_ROUNDS, *([Why.LONGER] if rounds_cap > config.max_rounds else [])]
        return Choice(policy=policy.id, action=Action.END, rationale=why, probability=1.0)
    if (now - past.started).total_seconds() >= config.max_minutes * 60:
        return Choice(policy=policy.id, action=Action.END, rationale=[Why.CAP_MINUTES], probability=1.0)
    misses = past.misses()
    just_broke = bool(past.decisions) and past.decisions[-1][0] is Action.BREAK
    if not just_broke and misses >= FRUSTRATED and since >= FRUSTRATED:
        return Choice(policy=policy.id, action=Action.BREAK, rationale=[Why.FRUSTRATION], probability=1.0)
    if not just_broke and break_at and since >= break_at:
        why = [Why.BREAK_DUE, *([Why.LONGER] if break_at > config.break_every else [])]
        return Choice(policy=policy.id, action=Action.BREAK, rationale=why, probability=1.0)
    # past a set length and still playing: only a later version gets here, and its rationale says why
    extra = [Why.LONGER] if longer_now else []

    failed = (
        Mode(past.answers[-1][0])
        if past.answers and not past.answers[-1][1] and past.answers[-1][0] in _MODE_VALUES_P
        else None
    )
    liked = likes or {}
    breather = policy.version >= MIX_FROM and past.breather()
    fit = config.fit if policy.version >= LEARNED_FROM else None
    band = (
        pathway.reached(lambda s: _shown(k, s), policy.version) if policy.version >= PATH_FROM else len(pathway.BANDS)
    )
    cands = [
        _candidate(
            k, s, past, config, now, policy, misses, failed, liked.get(s.mode.value, 0.0), breather, fit, seen, band
        )
        for s in policy.shapes
    ]
    if policy.version >= BALANCE_FROM:
        cands = _balance(cands, played, k)
    if policy.version >= PATH_FROM:
        cands = _pathway(cands, played, k, policy.version)
    freed: frozenset[Mode] = frozenset()
    if policy.version >= VARIETY_FROM:
        cands, freed = _variety(cands, band, policy.version, config, misses)
    tasted: frozenset[Mode] = frozenset()
    if policy.version >= MIX2_FROM:
        cands = _coverage(_kinds(cands, played, k), played, k)
        cands, tasted = _taste(cands, band, k, policy.version, key, misses, config)
    open_ = [c for c in cands if c.set_aside is None]
    if (
        not open_
    ):  # never stuck: drop the softer filters first, the prerequisite gap, then not yet; held-out and disabled never
        playable = [c for c in cands if c.set_aside not in (SetAside.HELD_OUT, SetAside.DISABLED, SetAside.DRAFT)]
        opened = [c for c in playable if c.set_aside not in (SetAside.NOT_YET, SetAside.LATER, SetAside.UNVOICED)]
        open_ = [c for c in opened if c.set_aside is not SetAside.PREREQUISITE] or opened or playable
    if policy.version >= ENGINE_FROM:
        # The shared engine (strata_python.recommend) draws: the same softmax of utility and the same area-balanced
        # uniform share as below, which it records as every candidate's chance; only the draw's own seed differs.
        probs, picked = _engine_draw(open_, policy, key, now)
        logged = [c.model_copy(update={"probability": probs.get(id(c), 0.0)}) for c in cands]
        pool = [c for c in logged if c.probability > 0]
        pick = next(c for c in pool if Mode(c.mode) is picked)
        rng = random.Random(f"{key}:seed")  # the round's seed, and a choice's second offer, come from here
        seed = rng.randrange(SEED_LIMIT)
    else:
        best = max(c.utility for c in open_)
        weights = [math.exp((c.utility - best) / policy.tau) for c in open_]
        total = sum(weights)
        if policy.version >= BALANCE_FROM:  # the uniform share goes to each open area alike, then each kind in it
            size = {a: sum(_AREA_OF[Mode(c.mode)] == a for c in open_) for a in {_AREA_OF[Mode(c.mode)] for c in open_}}
            uniform = {id(c): 1 / (len(size) * size[_AREA_OF[Mode(c.mode)]]) for c in open_}
        else:
            uniform = {id(c): 1 / len(open_) for c in open_}
        probs = {
            id(c): (1 - policy.epsilon) * w / total + policy.epsilon * uniform[id(c)]
            for c, w in zip(open_, weights, strict=True)
        }
        logged = [c.model_copy(update={"probability": probs.get(id(c), 0.0)}) for c in cands]
        pool = [c for c in logged if c.probability > 0]

        rng = random.Random(key)
        draw, seed = rng.random(), rng.randrange(SEED_LIMIT)
        # The first candidate whose running total passes the draw; the last when rounding leaves the total a hair under 1.
        pick = pool[
            min(bisect.bisect_right(list(itertools.accumulate(c.probability for c in pool)), draw), len(pool) - 1)
        ]
    top = max(c.utility for c in pool)
    rate = bool(config.rate_every) and (len(played) + 1) % config.rate_every == 0
    second = None
    if config.choice_every and past.since_choice() >= config.choice_every - 1:
        # utility@17: when the balance leaves no kind of another mechanic open, the second comes from those it set
        # aside, so the learner still has a real choice; the drawn candidate stays first, and another kind of the same
        # mechanic is the last resort.
        soft = [c for c in logged if c.set_aside in SOFT]
        second = _second(pick, pool, unlike_only=True) or _second(pick, soft, unlike_only=True)
        second = second or _second(pick, pool) or _second(pick, soft)
    if second is not None:
        # The second is put forward as the best of the rest, not by chance, so it never says "exploration".
        offers = [
            _offer(pick, config, seed, misses, top, key, not played, _mark(Mode(pick.mode), freed, tasted)),
            _offer(
                second,
                config,
                rng.randrange(SEED_LIMIT),
                misses,
                second.utility,
                key,
                not played,
                _mark(Mode(second.mode), freed, tasted),
            ),
        ]
        return Choice(
            policy=policy.id,
            action=Action.CHOICE,
            rationale=[Why.OFFER, *extra],
            probability=pick.probability,
            candidates=logged,
            offers=offers,
            rate=rate,
        )
    o = _offer(pick, config, seed, misses, top, key, not played, _mark(Mode(pick.mode), freed, tasted))
    return Choice(
        policy=policy.id,
        action=Action.ROUND,
        mode=o.mode,
        version=o.version,
        content=o.content,
        choices=o.choices,
        seed=o.seed,
        level=o.level,
        probe=o.probe,
        skill=o.skill,
        rationale=[*o.rationale, *extra],
        probability=pick.probability,
        candidates=logged,
        rate=rate,
    )


def _engine_draw(open_: Sequence[Candidate], policy: Policy, key: str, now: datetime) -> tuple[dict[int, float], Mode]:
    """The chance of each open candidate and the one drawn, by the shared engine: softmax of utility at `policy.tau`
    mixed with `policy.epsilon` of a uniform share spread over the areas and then the kinds in each."""
    d = recommend.decide(
        [recommend.Activity(c.mode, utility=c.utility, group=_AREA_OF[Mode(c.mode)]) for c in open_],
        preset=recommend.Preset(policy.id, temperature=policy.tau, slice_share=policy.epsilon, shortlist=None),
        id=key,
        person="",
        surface="flashtap",
        at=now.timestamp(),
    )
    chance = {c.id: c.chance or 0.0 for c in d.candidates}
    return {id(c): chance[c.mode] for c in open_}, Mode(d.offered[0].activity)


def _why(c: Candidate, misses: int, top: float, probed: bool = False, first: bool = False) -> list[Why]:
    why = [c.action]
    if probed:
        why.append(Why.PROBE)
    if c.contrast:
        why.append(Why.CONTRAST)
    if misses >= GUARDED:
        why.append(Why.EASIER)
    elif c.breather:
        why.append(Why.WARM_UP if first else Why.BREATHER)
    if c.liked > 0:
        why.append(Why.LIKED)
    if c.stepped > 0:
        why.append(Why.STEP_UP)
    elif c.stepped < 0 and misses < GUARDED and not c.breather:  # after misses or for a breather, that says why
        why.append(Why.SLOWER if c.slowed else Why.STEP_DOWN)
    if c.utility < top and not (c.breather and misses < GUARDED):
        # A breather's step is its reason, whatever drew its kind: the owner asked that "why this round" say it was
        # made easier to balance the hard ones, not only that it was a pick by chance.
        why.append(Why.EXPLORE)
    return why


def _mark(mode: Mode, freed: frozenset[Mode], tasted: frozenset[Mode]) -> Why | None:
    return Why.TASTE if mode in tasted else Why.VARIETY if mode in freed else None


def _offer(
    c: Candidate,
    config: Config,
    seed: int,
    misses: int,
    top: float,
    key: str,
    first: bool = False,
    mark: Why | None = None,
) -> Offer:
    m = Mode(c.mode)
    shape = next(s for s in SHAPES if s.mode is m)
    found = _probe_seed(m, c.level, c.probe, key) if c.probe is not None and c.level is not None else None
    return Offer(
        mode=m,
        version=shape.version,
        content=rounds.content_of(m),
        choices=config.choices if c.level is None else rounds.TEMPLATES[m].levels[c.level].choices,
        seed=seed if found is None else found,
        level=c.level,
        probe=None if found is None else c.probe,
        skill=c.skill,
        rationale=[*_why(c, misses, top, found is not None, first), *([mark] if mark else [])],
    )


def _probe_seed(mode: Mode, level: int, probe: str, key: str) -> int | None:
    """The first of `PROBE_TRIES` seeds, drawn from a generator of its own, whose round offers `probe`'s trap."""
    rng = random.Random(f"{key}:probe:{mode.value}")
    for _ in range(PROBE_TRIES):
        seed = rng.randrange(SEED_LIMIT)
        if probe in mistakes.traps(rounds.at_level(mode, level, seed)):
            return seed
    return None


def _second(first: Candidate, pool: Sequence[Candidate], unlike_only: bool = False) -> Candidate | None:
    """The best other candidate to offer beside `first`: of another mechanic if any is open, else (unless
    `unlike_only`) another kind."""
    mech = {s.mode: s.mechanic for s in SHAPES}
    others = [c for c in pool if c.mode != first.mode]
    unlike = [c for c in others if mech[Mode(c.mode)] is not mech[Mode(first.mode)]]
    best = unlike if unlike_only else unlike or others
    return max(best, key=lambda c: (c.utility, c.mode)) if best else None


def _last_played(past: Past, n: int) -> list[Mode]:
    """The last `n` kinds this sitting played, oldest first, without converting the rounds before them."""
    found: list[Mode] = []
    for action, mode in reversed(past.decisions):
        if action in (Action.ROUND, Action.CHOICE) and mode is not None and mode in _MODE_VALUES_P:
            found.append(Mode(mode))
            if len(found) == n:
                break
    return found[::-1]


def _candidate(
    k: Knowledge,
    shape: RoundShape,
    past: Past,
    config: Config,
    now: datetime,
    policy: Policy,
    misses: int,
    failed: Mode | None,
    liked: float = 0.0,
    breather: bool = False,
    fit: Learned | None = None,
    seen: dict[str, dict[str, float]] | None = None,
    band: int = len(pathway.BANDS),
) -> Candidate:
    w = policy.weights
    g = k.graph
    me = k.state(shape.primary)
    placing = k.counted < PLACING
    held = shape.mode in rounds.HELD_OUT and policy.version >= TRANSFER_FROM
    due = (
        held
        and me.p >= MASTERED
        and k.practised.get(shape.primary, 0) >= CHECK_AFTER
        and not k.transferred(shape.primary)
    )
    if due:
        action = Why.TRANSFER
    elif not me.seen:
        action = Why.PLACEMENT if placing else Why.INTRODUCE
    elif me.p < MASTERED:
        action = Why.PRACTISE
    elif me.own and me.recall(now) < DUE:  # a skill a grown-up said they can do, with no answer yet, is consolidated
        action = Why.REVIEW
    else:
        action = Why.CONSOLIDATE

    level, stepped, eased = _step(k, shape, misses, breather) if policy.version >= STEPS_FROM else (None, 0, False)
    stair = k.stairs.get(shape.mode)
    slowed = policy.version >= MIX_FROM and stair is not None and stair.slowed and stepped < 0
    laid = config.choices if level is None else rounds.TEMPLATES[shape.mode].levels[level].choices
    p_right = k.p_right(shape.skills, shape.options(laid, level))
    before = g.before.get(shape.primary, frozenset())
    ready = min((k.p(q) for q in before), default=1.0)
    learning = (1 - me.p) * ready
    reach = sum(1 for s in before | g.after.get(shape.primary, frozenset()) if not k.state(s).seen)
    if policy.version >= WORDS_FROM and me.seen and me.p >= MASTERED:
        # A known skill's answer places nothing new: a right one lifts its prerequisites no further than they are,
        # and it is hardly ever wrong. Before utility@8 Same letter, known, kept the reach of every letter kind still
        # closed behind it and was played over and over while Capitals, which opens the sounds, waited.
        reach = 0
    information = entropy(p_right) * (1 + w.reach * reach) * (w.placing if placing else 1.0)
    retention = 1 - me.recall(now) if me.own and me.p >= MASTERED else 0.0
    played = _last_played(past, 4)  # every candidate asks, so never the whole sitting
    switch = 1.0 if played and next(s for s in SHAPES if s.mode is played[-1]).mechanic is not shape.mechanic else 0.0
    enjoyment = 0.7 * max(0.0, 1 - abs(p_right - 0.75) / 0.75) + 0.3 * switch + w.liked * liked
    frustration = (1 - p_right) * (1 + misses)
    recent = played[-4:]
    repetition = sum(m is shape.mode for m in recent) / 4

    contrast, diagnostic = False, 0.0
    if failed is not None and failed is not shape.mode:
        lost = next(s for s in SHAPES if s.mode is failed)
        shared = set(shape.skills) & set(lost.skills)
        if shared and set(lost.skills) - set(shape.skills):
            contrast = True
            diagnostic = sum(entropy(k.p(s)) for s in shared) / len(shared)

    probe, misconception = _probe(k, shape.mode, level) if policy.version >= PROBES_FROM else (None, 0.0)

    set_aside: SetAside | None = None
    held_back = shape.mode in STORY_HELD_KINDS and policy.version < OPENS_HELD_FROM
    if policy.version >= DISABLED_FROM and (
        held_back
        or shape.mode in (rounds.DISABLED if policy.version >= SPOKEN_FROM else SPOKEN)
        or (policy.version >= MIX2_FROM and shape.mode.value in {*config.broken, *config.held})
    ):
        set_aside = SetAside.DISABLED
    elif policy.version >= LIVE_FROM and config.live is not None and shape.mode.value not in config.live:
        set_aside = SetAside.DRAFT
    elif held and not due:
        set_aside = SetAside.HELD_OUT
    elif any((k.state(q).own >= 2 or k.state(q).told) and k.p(q) < 0.3 for q in before):
        set_aside = SetAside.PREREQUISITE  # a known gap says more than not yet shown, so it is named first
    elif policy.version >= OPENS_FROM and not all(_shown(k, q) for q in needs(shape, g, policy.version)):
        set_aside = SetAside.NOT_YET
    elif policy.version >= PATH_FROM and pathway.band_of(policy.version).get(shape.mode, 0) > band:
        set_aside = SetAside.LATER
    elif policy.version >= PATH_FROM and shape.mode in SAYS_SOUNDS and _unvoiced(config, shape.mode):
        set_aside = SetAside.UNVOICED
    elif misses >= (HARD_MISSES if policy.version >= MIX2_FROM else GUARDED) and p_right < 0.6:
        set_aside = SetAside.FRUSTRATION
    elif played[-2:] == [shape.mode, shape.mode]:
        set_aside = SetAside.REPEAT

    ahead = policy.version >= QUICK_FROM and not due and me.p < MASTERED and not breather
    # Summed in this order, as every version before 14 did, so a replay rounds to the same last digit.
    utility = (
        w.learning * learning
        + w.information * information
        + w.retention * retention
        + w.enjoyment * enjoyment
        - w.frustration * frustration
        - w.repetition * repetition
        + w.diagnostic * diagnostic
        + w.misconception * misconception
        + w.transfer * due
        + (w.ahead if ahead else 0.0)
    )
    novel = policy.version >= MIX2_FROM and shape.mode not in k.stairs and not held
    if novel:
        utility += w.novelty
    kind_missed = (
        min(MISS_CAP, sum(1 for r in [r for m, r in past.answers if m == shape.mode][-MISS_WINDOW:] if not r))
        if policy.version >= MIX2_FROM
        else 0
    )
    utility -= w.kind_misses * kind_missed
    if fit is not None or seen is not None:
        steps = len(rounds.TEMPLATES[shape.mode].levels)
        x = {
            "learning": learning,
            "information": information,
            "retention": retention,
            "diagnostic": diagnostic,
            "misconception": misconception,
            "transfer": float(due),
            "ahead": float(ahead),
            "bias": 1.0,
            "p_right": p_right,
            "sweet": max(0.0, 1 - abs(p_right - 0.75) / 0.75),
            "level_share": (level or 0) / (steps - 1) if steps > 1 else 0.0,
            "step_up": float(stepped > 0),
            "step_down": float(stepped < 0),
            "breather": float(eased),
            "slowed": float(slowed),
            "contrast": float(contrast),
            "new": float(action in (Why.PLACEMENT, Why.INTRODUCE)),
            "review": float(action is Why.REVIEW),
            "consolidate": float(action is Why.CONSOLIDATE),
            "known": me.p,
            "evidence": min(1.0, math.log1p(me.own) / math.log1p(20)),
            "repetition": repetition,
            "switch": switch,
            "liked": liked,
            "misses": float(min(misses, FRUSTRATED)),
            "position": len(played) / config.max_rounds,
            "struggling": (1 - sum(k.recent) / len(k.recent)) if k.recent else 0.0,
            "stage": sum(k.p(s) for s in g.skills) / len(g.skills) if g.skills else 0.0,
        }
        if seen is not None:
            seen[shape.mode] = {f: round(v, 6) for f, v in x.items()}
        if fit is not None:  # the learning terms by the fit's weights; enjoyment, frustration and repetition as set
            rest = w.enjoyment * enjoyment - w.frustration * frustration - w.repetition * repetition
            utility = learned_score(fit.weights, x) + rest + (w.novelty if novel else 0.0) - w.kind_misses * kind_missed
    return Candidate(
        mode=shape.mode,
        skill=shape.primary,
        action=action,
        contrast=contrast,
        p_right=round(p_right, 6),
        learning=round(learning, 6),
        information=round(information, 6),
        retention=round(retention, 6),
        enjoyment=round(enjoyment, 6),
        frustration=round(frustration, 6),
        repetition=round(repetition, 6),
        diagnostic=round(diagnostic, 6),
        liked=round(liked, 6),
        level=level,
        stepped=stepped,
        probe=probe,
        misconception=misconception,
        breather=eased,
        slowed=slowed,
        utility=round(utility, 6),
        probability=0.0,
        set_aside=set_aside,
    )


def needs(shape: RoundShape, g: Graph, version: int = POLICY_VERSION) -> frozenset[str]:
    """The taught skills a kind waits on (utility@7): each named skill's strong prerequisites, and every named skill
    but its primary that a practice kind teaches; from utility@8 also the first words for a letter kind, and Capitals
    for a sound kind; from utility@15 the first words and Missing number for a days or months kind."""
    need: set[str] = set()
    for s in shape.skills:
        if s != shape.primary:
            need.add(s)
        need |= g.before.get(s, frozenset())
    # The scheduler's own waits (not graph edges): from utility@25 a kind never waits on a skill the pathway places in a
    # band after its own, which would have it wait on what the pathway keeps closed (the bundle puts naming shapes in a
    # later band than the letters, which waited on them as one of the first words).
    extra: set[str] = set()
    if version >= WORDS_FROM:
        if any(s.startswith("literacy.") for s in shape.skills):
            extra |= FIRST_WORDS
        if any(s.startswith(_SOUND_STRANDS) for s in shape.skills):
            extra |= LETTERS_KNOWN
    if version >= TIME_FROM and any(s.startswith(_TIME_STRAND) for s in shape.skills):
        extra |= TIME_WAITS
    if version >= STRUCTURED_FROM and shape.mode in STRUCTURED_KINDS:
        extra |= STRUCTURED_WAITS
    if version >= CHARTS_FROM and shape.mode in CHART_WAITS:
        extra |= CHART_WAITS[shape.mode]
    if version >= BUILD_FROM and shape.mode in BUILD_WAITS:
        extra |= BUILD_WAITS[shape.mode]
    if version >= EQUATIONS_FROM and shape.mode in EQUATION_WAITS:
        extra |= EQUATION_WAITS[shape.mode]
    if version >= pathway.BUNDLE_FROM and shape.mode in pathway.band_of(version):
        mine, where = pathway.band_of(version)[shape.mode], pathway.band_of_skill(version)
        extra = {s for s in extra if where.get(s, 0) <= mine}
    need |= extra
    taught = TAUGHT if version >= EQUATIONS_FROM else TAUGHT - UNASSESSED_BEFORE_29
    taught = taught - NOT_WAITED_ON  # Find the number is shown, never a wait: the first steps' order is the owner's
    return frozenset(need & taught) - {shape.primary}


# How far past a learner's furthest open band the voice is made ahead (`within_reach`): one band, so the next topics
# are voiced before the learner opens them, and the topics beyond, which may be weeks away, wait until they are near.
AHEAD = 1


def furthest_band(k: Knowledge, ahead: int = AHEAD) -> int:
    """The last band the voice is made for: `ahead` past the furthest open to them (`pathway.reached`)."""
    return pathway.reached(lambda s: _shown(k, s)) + ahead


def within_reach(k: Knowledge, ahead: int = AHEAD) -> frozenset[Mode]:
    """The kinds of round a learner can meet soon: every practice kind in the pathway's bands up to `ahead` past the
    furthest open to them (`pathway.reached`), and the transfer kind that checks each one's skill. What the voice build
    makes clips for (jobs.voice_build); a kind beyond it still plays, in the browser's voice."""
    last = furthest_band(k, ahead)
    practice = {m for band, (_, modes) in enumerate(pathway.BANDS) if band <= last for m in modes}
    checks = {rounds.TRANSFER[SHAPE[m].primary] for m in practice if SHAPE[m].primary in rounds.TRANSFER}
    return frozenset(practice | checks)


def _shown(k: Knowledge, skill: str) -> bool:
    """Shown by success: rated known on evidence of its own (answers or a grown-up), never on the graph's say-so."""
    return k.state(skill).seen and k.p(skill) >= MASTERED


def _probe(k: Knowledge, mode: Mode, level: int | None) -> tuple[str | None, float]:
    """The misconception a round of `mode` at `level` would check, and its bonus: the suspected first, then by id."""
    if level is None:
        return None, 0.0
    able = [
        (m, t)
        for m, t in k.mistakes.items()
        if t.open and mode in mistakes.PROBES.get(m, {}) and level >= mistakes.PROBES[m][mode]
    ]
    if not able:
        return None, 0.0
    m, t = min(able, key=lambda x: (x[1].status is not Status.SUSPECTED, x[0]))
    return m, 1.0 if t.status is Status.SUSPECTED else 0.5


def _step(k: Knowledge, shape: RoundShape, misses: int, breather: bool = False) -> tuple[int, int, bool]:
    """The step a round of `shape` is played at, whether that is harder (1) or easier (-1) than the last one, and
    whether it was laid a step below its stair as a breather (utility@13). After misses the step is eased already."""
    steps = len(rounds.TEMPLATES[shape.mode].levels)
    stair = k.stairs.get(shape.mode)
    # no stair yet: the easiest step, or halfway up for a skill already known
    start = steps // 2 if k.p(shape.primary) >= MASTERED else 0
    level = stair.level if stair is not None else start
    eased = False
    if misses >= GUARDED:
        level = max(0, level - 1)
    elif breather and level > 0:
        level, eased = level - 1, True
    if stair is None:
        return level, 0, eased
    return level, (level > stair.last) - (level < stair.last), eased


_SAY: dict[Why, str] = {
    Why.PLACEMENT: "Finding where to start, a first look at: {skill}.",
    Why.INTRODUCE: "Something new: {skill}.",
    Why.PRACTISE: "Practising: {skill}.",
    Why.REVIEW: "Back for review, so it is not forgotten: {skill}.",
    Why.CONSOLIDATE: "Keeping it going: {skill}.",
    Why.CONTRAST: "It leaves out part of the last round, to see which part was hard.",
    Why.EASIER: "One likely to go right, after a few misses.",
    Why.EXPLORE: "Not the top pick: a few are chosen by chance, so the plan keeps learning.",
    Why.BREAK_DUE: "{rounds} played so far.",
    Why.FRUSTRATION: "A break, after a few misses in a row.",
    Why.CAP_ROUNDS: "A session is {cap} at most.",
    Why.CAP_MINUTES: "A session is {minutes} minutes at most.",
    Why.OFFER: "Two to pick from, so they choose what comes next.",
    Why.LIKED: "They have liked this kind of round.",
    Why.STEP_UP: "A step harder than last time: {step}.",
    Why.STEP_DOWN: "A step easier than last time: {step}.",
    Why.PROBE: "It offers a likely mix-up ({probe}), to tell a mix-up from a slip.",
    Why.TRANSFER: "Known in its own kind of round, so checked in a new one, to see that it carries over: {skill}.",
    Why.LONGER: "Going better than usual, so this run is longer.",
    Why.VARIETY: "Nothing new was open, so here is something new to try.",
    Why.TASTE: "A small taste of something harder, to see how far they could go.",
    Why.SLOWER: "A step easier, as the last one of these took them much longer than usual: {step}.",
    Why.BREATHER: "The last {mix} rounds were hard ones, so this one is a step easier, to balance them out: {step}.",
    Why.WARM_UP: "The first round of the session, so a step easier, to start gently: {step}.",
    Why.TRIAL_CALIBRATION: "A quick calibration check on a newly reviewed round.",
    Why.TRIAL_RAMP: "A carefully limited trial of a newly reviewed round.",
    Why.MADE: "One of the rounds made ready for today: {skill}.",
    Why.STORED: "Made from this kind's reviewed or published version.",
    Why.WATCH: "A new round, being watched as it is first played.",
    Why.GENTLE: "The first after some time away, so one that is likely to go right.",
    Why.BACK: "Missed earlier today with no second go, so it is back once more.",
    Why.FOLLOW: "The last one of this kind was missed, so here is another at the same step straight away.",
    Why.AGAIN: "No round made for today is left to play for the first time, so this one has come round again.",
}


_WORDS = {1: "one", 2: "two", 3: "three", 4: "four"}  # MIX in words, for the breather's sentence


_MODE_VALUES_P = frozenset(m.value for m in Mode)


def step_says(
    mode: str | None,
    level: int | None,
    templates: Mapping[str, "RuntimeTemplate"] | None = None,
) -> str:
    """A step of difficulty in a grown-up's words ("numbers to 10, 4 to pick from"); empty for no step."""
    if mode is None or level is None:
        return ""
    if templates is not None:
        from flashtap.templates.runtime import split_candidate_key

        tid = split_candidate_key(mode)[0]
        if tid in templates:
            return templates[tid].step_label(level)
        if mode in templates:
            return templates[mode].step_label(level)
    if mode in _MODE_VALUES_P:
        levels = rounds.TEMPLATES[Mode(mode)].levels
        return levels[level].says if 0 <= level < len(levels) else ""
    return ""


def explain(
    c: Choice,
    titles: Mapping[str, str],
    config: Config,
    rounds_played: int,
    picked: int | None = None,
    *,
    templates: Mapping[str, "RuntimeTemplate"] | None = None,
) -> str:
    """The rationale in words, for the grown-up (the codes stay in the log). A choice picked is explained by the
    offer picked, after the choice itself."""
    o = c.offered(picked)
    step = step_says(o.mode, o.level, templates) if o is not None else step_says(c.mode, c.level, templates)
    skill_id = o.skill if o is not None else c.skill or ""
    skill = titles.get(skill_id, skill_id)
    played = f"{rounds_played} round" + ("" if rounds_played == 1 else "s")
    cap = f"{config.max_rounds} round" + ("" if config.max_rounds == 1 else "s")
    codes = [*c.rationale, *(o.rationale if o is not None else [])]
    probe_id = (o.probe if o is not None else c.probe) or ""
    known = content.load().misconceptions.get(probe_id)
    probe = known.title.lower() if known is not None else probe_id
    said = dict(_SAY)
    if c.action in (Action.BREAK, Action.END):  # a run that has just ended longer than set, in the past tense
        said[Why.LONGER] = "It went better than usual, so it ran longer."
    return " ".join(
        said[w].format(
            skill=skill, rounds=played, cap=cap, minutes=config.max_minutes, step=step, probe=probe, mix=_WORDS[MIX]
        )
        for w in codes
    )
