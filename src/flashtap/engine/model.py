"""The adaptive engine's learner model: what the evidence says each skill's chance of being known is, the skill graph
filling in what has not been seen, and how likely a learner is to get a given round right.

It is the P2 estimators' BKT (src/flashtap/learners/estimators.py) with three changes the scheduler needs (spec §10,
§12, §13):

- **The skill graph places a learner.** A right answer to a round written to assess a skill (primary) raises every
  strong prerequisite that has no evidence of its own towards that skill's estimate: knowing how many are in a group
  by the last number counted implies counting objects. A wrong primary answer lowers every dependent with no evidence
  of its own to at most that skill's estimate. So a few probes place a learner anywhere in the graph, from evidence and
  never from an age, and a skill's own evidence always takes over from what was inferred.
- **A round needs all its skills.** P(right) = P(all known)(1 - slip) + (1 - P(all known)) guess, with P(all known) the
  product of the estimates of every skill the round names (primary, secondary and confound alike): a Counting round
  is lost by a learner who counts but cannot read the numeral. This is the prediction the held-out log loss scores.
- **Retention.** Each skill keeps a half-life, one day after its first right answer, doubled by a right answer at
  least a day after the last, halved by a wrong one; the chance it is still recalled is 2^(-days since / half-life).
  The scheduler uses it to bring a skill back for review (§13 "spaced reviews"); the prediction does not, until real
  delayed answers say how much forgetting there is (§13 "calibrate retention schedules on real delayed recall data").

**Steps of difficulty** (spec §6; `rounds.Level`). Each kind of round keeps a staircase (`Stair`): the step the
learner's last round of that kind was played at, moved up after `Params.up` first answers right in a row at it and down
after `Params.down` missed in a row. A right answer at a harder step than the stair's (or a miss at an easier one) moves
the stair there at once. From policy `utility@9` (0.19.0) it is up after every right first answer and down after every
miss: the owner asked for it to "keep increasing all the time they are got right" so it finds a learner's level
quickly, and a miss brings it back as quickly. Before that it was up after three and down after two (`SLOW_STAIR`),
which settled where most first answers go right but walked a learner who could already do it up one step per three
rounds; replay folds an older decision's log with those numbers. From `utility@10` (0.21.0) the climb slows while the
learner is struggling anywhere: once a quarter of their last eight first answers at a step, over every kind, were
missed, a stair needs two right in a row to step up, and three once half were (`Knowledge.up`); the owner found the
climb a little fast and asked that a hard time in one area slow it in the others, so a learner is not overwhelmed.
From `utility@13` (0.30.0) how long a right first answer took moves the stair too (`Knowledge.pace`): the owner found
the time taken to answer the strongest clue to a step being too hard, and asked that a very slow answer ease the step
back, unless similar ones went quickly before, which says more about attention than difficulty. Each time is set
against the learner's own times on the same kind, at the same step when there are `TIMED` of them, else at the easier
steps: only their own hands, device and the kind's own prompt are in the comparison (the §10 confounds). A right answer
at least `Params.slow` times that median holds the step (no climb), and one at least `Params.very_slow` times it eases
the step down as a miss does, unless the learner has given `PROVEN` quick right answers at that step or a harder one,
in which case it holds: their mind was elsewhere. A second very slow answer in a row at that kind eases even then: two
slow in a row is the round, not the moment. A first answer slower than `fluency.AWAY` was a pause and holds. An eased
slow answer counts as hard in the struggle window too, so it slows the climb elsewhere as a miss does.
Only rounds the engine made at a step move a stair; rounds played by hand carry none.
The step changes the chance of a lucky answer (more tiles, less luck), not the skill's estimate: BKT stays one
estimate per skill, over every step it was seen at (the spec's "core capability + parameters", §4).

A grown-up's override (`evidence.Told`) sets a skill's estimate when it was made and marks it as having evidence of
its own, so the graph no longer fills it in; "can do it" lifts its unseen prerequisites as a right answer would, and
"not yet" caps its unseen dependents as a miss would (§13: "rapid acceleration, regression and manual overrides").

**Transfer** (`learners/transfer.py`): each skill's right primary answers in its practice kinds and its answers in
its transfer kind are kept, the same rules the Learner screen uses, so the scheduler knows when a skill rated known
in practice is due a check in its second form, and when that check has passed. They move no estimate beyond the
answer itself.

**Misconceptions** (`learners/misconceptions.py`): each attempt's traps are folded into one tally per misconception
(`mistakes`), the same fold the Learner screen uses, so the scheduler can check a suspected one with a round that
offers its trap. They move no estimate: the answers were already counted as wrong. Nor does speed: how quickly a
learner answers is reported (`learners/fluency.py`) and moves no estimate (§10); from `utility@13` it moves only the
stairs, the step a kind is played at, which is how hard the next round is, not what the learner knows.

Which answers count, and for which skill, is `evidence.judge`, shared with the Learner screen, so the engine and the
grown-up's report never count differently. The fold is incremental and ordered (`evidence.ordered`), so the same log
always gives the same knowledge, which a replay of the engine's decisions relies on (`replay.py`).
"""

import math
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from typing import Literal, TypedDict

from flashtap import content, rounds
from flashtap.content import Registry
from flashtap.content.model import Relation
from flashtap.learners import taps
from flashtap.learners.estimators import PLACE_GUESS
from flashtap.learners.evidence import TOLD_P, Event, Told, judge, ordered, rushed_miss
from flashtap.learners.fluency import AWAY
from flashtap.learners.misconceptions import Tally
from flashtap.learners.misconceptions import observe as tally
from flashtap.learners.transfer import is_practice, is_transfer, passed
from flashtap.mechanics import PLACE, Mechanic, Mode
from flashtap.templates import helpers
from flashtap.templates.domains import timekeeping as _timekeeping

DAY = 86400.0
TIMED = 3  # right first answers at a kind (at a step, or at the easier ones) before a time is judged slow or not
KEPT = 12  # the latest right first answers' times kept per kind
TWO_TILES = 2  # a round with this many options is right by luck half the time (`Params.two_tile_up`)
STEADY = 2  # right first answers in a row at a kind's top step before it is steady there (`Stair.topped`)
PROVEN = 2  # quick right answers at a step or harder before a very slow one there is taken as attention, not difficulty


@dataclass(frozen=True)
class Params:
    """BKT's numbers. The defaults are the P2 estimator's; `simulate.fit` chooses them from training learners."""

    prior: float = 0.2
    learn: float = 0.1
    slip: float = 0.1
    imply: float = 0.9  # a right primary answer lifts its unseen prerequisites to this share of its own estimate
    up: int = 1  # first answers right in a row at a step before the next step up (utility@9 on; 3 before)
    down: int = 1  # missed in a row at a step before the step below (utility@9 on; 2 before)
    # utility@10 on: the learner's last `calm` first answers at a step, over every kind; while a share of them were
    # missed, every stair needs more right in a row to step up (`Knowledge.up`). 0 turns it off (9 and before).
    calm: int = 8
    # utility@13 on: a right first answer this many times the learner's own median on the kind holds the step, and
    # `very_slow` times eases it down (`Knowledge.pace`). 0 turns timing off (12 and before).
    slow: float = 1.75
    very_slow: float = 2.5
    # utility@64 on: how far a rushed miss (`evidence.rushed_miss`) moves a skill's estimate, of a considered miss's
    # move. 1 turns it off (63 and before). The stairs and the half-life still take the miss whole: the plan asks only
    # for the estimate, and a learner hurrying is no reason to keep them on a step they are missing.
    rushed: float = taps.RUSHED_WEIGHT
    # utility@65 on: right in a row before a step up from a round with two tiles, where a guess is right half the time
    # and one lucky tap moved a guesser up. 1 asks no more there than anywhere else (64 and before).
    two_tile_up: int = 2

    def label(self) -> str:
        return f"prior {self.prior:g}, learn {self.learn:g}, slip {self.slip:g}"


@dataclass(frozen=True)
class Graph:
    """The strong prerequisites between the skills the rounds assess, closed over the whole content graph: a chain
    through a skill no round assesses yet still links its two ends. `before[s]` are the skills s needs; `after[s]`
    the skills that need s; `direct` the content graph's own strong edges (each skill's immediate prerequisites, every
    skill in the packs), kept so `without` can close the graph again."""

    skills: tuple[str, ...]
    before: Mapping[str, frozenset[str]]
    after: Mapping[str, frozenset[str]]
    direct: Mapping[str, frozenset[str]] = field(default_factory=dict[str, frozenset[str]])

    def depth(self, skill: str) -> int:
        """The longest chain of prerequisites under `skill`: 0 for a skill that needs none."""
        return max((self.depth(q) + 1 for q in self.before.get(skill, frozenset())), default=0)

    def without(self, gone: Iterable[str]) -> "Graph":
        """The graph as it was before `gone` joined it: those skills and every chain through them left out, closed
        again over the content graph's own edges. Dropping them from the closed graph alone kept what a chain through
        them linked: a quarter of a shape (utility@18) sits between Shapes and the clock's quarters, so the clock's
        quarters still needed Shapes on the older graph (Codex on #80)."""
        out = frozenset(gone)
        return _closed(tuple(s for s in self.skills if s not in out), self.direct, out)


def _closed(wanted: tuple[str, ...], direct: Mapping[str, frozenset[str]], gone: frozenset[str] = frozenset()) -> Graph:
    """The graph over `wanted`, each closed over `direct`'s chains that do not pass through `gone`."""
    keep = set(wanted)

    def closure(s: str) -> set[str]:
        seen: set[str] = set()
        frontier = set(direct.get(s, frozenset())) - gone
        while frontier:  # the packs refuse prerequisite cycles (content check), so this ends
            seen |= frontier
            frontier = {p for q in frontier for p in direct.get(q, frozenset())} - seen - gone
        return seen

    before = {s: frozenset(closure(s) & keep) for s in wanted}
    after = {s: frozenset(d for d in wanted if s in before[d]) for s in wanted}
    return Graph(wanted, before, after, direct)


def graph(registry: Registry | None = None, skills: Iterable[str] | None = None) -> Graph:
    r = registry or content.load()
    wanted = tuple(
        sorted(set(skills) if skills is not None else {s for t in rounds.TEMPLATES.values() for s, _ in t.skills})
    )
    direct: dict[str, set[str]] = {}
    for e in r.edges:
        if e.relation is Relation.PREREQUISITE_STRONG:
            direct.setdefault(e.target, set()).add(e.source)
    return _closed(wanted, {s: frozenset(p) for s, p in direct.items()})


def graph_for_skills(skills: Iterable[str], registry: Registry | None = None) -> Graph:
    """Build a prerequisite closure over an explicit set of skills (used by `utility@62+` with DB templates)."""
    return graph(registry, skills=skills)


@dataclass
class SkillState:
    p: float
    own: int = 0  # counted answers of its own; 0 means the estimate is the prior or inferred from the graph
    right: int = 0
    last_seen: datetime | None = None  # the latest counted answer
    last_right: datetime | None = None
    half_life: float = 0.0  # days; 0 until the first right answer
    told: bool = False  # a grown-up's override set it: evidence of its own, so the graph leaves it alone

    @property
    def seen(self) -> bool:
        """Whether anything but the graph speaks for it: an answer of its own, or a grown-up."""
        return self.own > 0 or self.told

    def recall(self, now: datetime) -> float:
        """The chance it is still remembered `now`: 1 just after a right answer, halving every half-life."""
        if self.last_right is None or self.half_life <= 0:
            return 0.0
        days = max(0.0, (now - self.last_right).total_seconds() / DAY)
        return 2 ** (-days / self.half_life)


Pace = Literal["quick", "slow", "dawdled", "eased"]
"""How a first answer's time moves its kind's stair (`Knowledge.pace`): quick (or not judged) climbs, slow holds,
dawdled (very slow where quick before) holds, eased steps down."""


@dataclass
class Stair:
    """One kind of round's step of difficulty for a learner: where the next round of it is played, and the run at it."""

    level: int  # the step the next round of this kind is played at (before any easing after misses)
    last: int  # the step its last round was played at
    right: int = 0  # first answers right in a row at `level`
    wrong: int = 0  # missed (or eased by a slow answer) in a row at `level`
    dawdled: bool = False  # its last first answer was very slow and held as attention, not eased (utility@13)
    slowed: bool = False  # its last move was down after a slow right answer, not a miss (utility@13)
    topped: bool = False  # it has been steady at its top step: `STEADY` right in a row there, once (utility@65)

    def climb(self, level: int, right: bool, steps: int, up: int = 1, down: int = 1, pace: Pace = "quick") -> None:
        """Take a first answer at `level`: up on a right one, down on a miss; from utility@13 a slow right one holds
        and an eased one goes down as a miss does (`Knowledge.pace`)."""
        self.last = level
        move = "down" if not right or pace == "eased" else "up" if pace == "quick" else "hold"
        self.dawdled = pace == "dawdled"
        self.slowed = False
        if level != self.level:
            # A round at another step (eased after misses, a breather, or a pick from a choice) speaks for the stair
            # only when it says more than the stair knows: up at a harder step, or down at an easier one.
            if not ((move == "up" and level > self.level) or (move == "down" and level < self.level)):
                return
            self.level, self.right, self.wrong = level, 0, 0
        if move == "up":
            self.right, self.wrong = self.right + 1, 0
        elif move == "down":
            self.right, self.wrong = 0, self.wrong + 1
        else:  # a slow right answer is not a clean one: it ends a run of right answers and starts no run of misses
            self.right = 0
        if self.level == steps - 1 and self.right >= STEADY:
            self.topped = True
        if self.right >= up and self.level < steps - 1:
            self.level, self.right = self.level + 1, 0
        elif self.wrong >= down and self.level > 0:
            self.level, self.wrong = self.level - 1, 0
            self.slowed = right


def guess(options: int) -> float:
    """The chance of a lucky first answer: 1 in the tiles for a one-tap round, `PLACE_GUESS` for an arrangement."""
    return 1 / options if options else PLACE_GUESS


@dataclass
class Knowledge:
    """Every skill's state after folding a log, oldest first. `observe` takes one more attempt; `p_right` predicts one."""

    graph: Graph
    params: Params = field(default_factory=Params)
    skills: dict[str, SkillState] = field(default_factory=dict[str, SkillState])
    shown: set[str] = field(default_factory=set[str])
    counted: int = 0  # counted answers over every skill
    stairs: dict[str, Stair] = field(default_factory=dict[str, Stair])  # per template/kind key, once played at a step
    recent: list[bool] = field(default_factory=list[bool])  # the last `params.calm` first answers at a step, any kind
    # Per template/kind key: latest `KEPT` right first answers at a step that were not pauses, (step, seconds).
    times: dict[str, list[tuple[int, float]]] = field(default_factory=dict[str, list[tuple[int, float]]])
    mistakes: dict[str, Tally] = field(default_factory=dict[str, Tally])  # per misconception a round has offered
    # Optional step counts per candidate key (`utility@62+` DB templates), overriding `rounds.TEMPLATES`.
    step_counts: Mapping[str, int] = field(default_factory=dict[str, int])
    # Per skill: counted primary answers right in its practice kinds, and its transfer answers, oldest first
    # (learners/transfer.py): what the scheduler needs to know whether a transfer check is due.
    practised: dict[str, int] = field(default_factory=dict[str, int])
    transfers: dict[str, list[bool]] = field(default_factory=dict[str, list[bool]])

    def state(self, skill: str) -> SkillState:
        s = self.skills.get(skill)
        if s is None:
            s = self.skills[skill] = SkillState(p=self.params.prior)
        return s

    def p(self, skill: str) -> float:
        return self.state(skill).p

    def p_right(self, skills: Sequence[str], options: int) -> float:
        """The chance of a right first answer to a round needing `skills`, offering `options` tiles (0: arranged)."""
        known = math.prod(self.p(s) for s in skills)
        return known * (1 - self.params.slip) + (1 - known) * guess(options)

    def observe(self, e: Event) -> None:
        if e.trial:
            return
        tally(self.mistakes, e)
        if e.level is not None and e.struck is None:
            if e.mode in self.step_counts:
                stair_key: str = e.mode
                steps = self.step_counts[e.mode]
            elif e.mode in _MODE_VALUES:
                mode = Mode(e.mode)
                stair_key = mode
                steps = len(rounds.TEMPLATES[mode].levels)
            else:
                stair_key = e.mode
                steps = max(e.level + 1, 1)
            stair = self.stairs.setdefault(stair_key, Stair(level=e.level, last=e.level))
            pace = self.pace(e, stair.dawdled)
            up = max(self.up(), self.params.two_tile_up) if e.options == TWO_TILES else self.up()
            stair.climb(e.level, e.first_correct, steps, up, self.params.down, pace)
            if self.params.calm:
                self.recent = [*self.recent, e.first_correct and pace != "eased"][-self.params.calm :]
            if self.params.very_slow and e.first_correct and 0 <= e.seconds <= AWAY:
                self.times[stair_key] = [*self.times.get(stair_key, []), (e.level, e.seconds)][-KEPT:]
        for u in judge(e, self.shown):
            if not u.counted:
                continue
            self.counted += 1
            s = self.state(u.skill)
            s.p += (self._update(s.p, e.first_correct, e.options) - s.p) * (
                self.params.rushed if rushed_miss(e) else 1.0
            )
            s.own += 1
            s.last_seen = e.presented_at
            if e.first_correct:
                s.right += 1
                if s.last_right is None:
                    s.half_life = 1.0
                elif (e.presented_at - s.last_right).total_seconds() >= DAY:
                    s.half_life *= 2
                s.last_right = e.presented_at
            elif s.half_life > 0:
                s.half_life = max(1.0, s.half_life / 2)
            if u.role == "primary":
                self._spread(u.skill, e.first_correct)
                if is_transfer(e, u.skill, u.role):
                    self.transfers.setdefault(u.skill, []).append(e.first_correct)
                elif e.first_correct and is_practice(e):
                    self.practised[u.skill] = self.practised.get(u.skill, 0) + 1

    def pace(self, e: Event, dawdled: bool = False) -> Pace:
        """How a first answer at a step moves its stair, by its time against the learner's own on the kind
        (utility@13; the module's docstring). `dawdled`: the kind's last answer was already held as very slow."""
        if not self.params.very_slow or not e.first_correct or e.level is None:
            return "quick"
        if not 0 <= e.seconds <= AWAY:
            return "slow"  # a pause: nothing to read in it, so no climb and no ease
        times = self.times.get(e.mode, [])
        same = [s for lv, s in times if lv == e.level]
        ref = same if len(same) >= TIMED else [s for lv, s in times if lv <= e.level]
        if len(ref) < TIMED:
            return "quick"  # too few of their own times to call any one slow
        typical = statistics.median(ref)
        if typical <= 0 or e.seconds < self.params.slow * typical:
            return "quick"
        if e.seconds < self.params.very_slow * typical:
            return "slow"
        quick = sum(1 for lv, s in times if lv >= e.level and s < self.params.slow * typical)
        return "dawdled" if quick >= PROVEN and not dawdled else "eased"

    def struggling(self) -> int:
        """How hard the last few rounds have gone, over every kind (utility@10): 0 while few were missed, 1 once a
        quarter of the last `params.calm` first answers at a step were, 2 once half were. Needs half a window of
        answers, so a new learner's first miss is not a struggle."""
        n = len(self.recent)
        if not self.params.calm or n < max(1, self.params.calm // 2):
            return 0
        missed = n - sum(self.recent)
        return 2 if 2 * missed >= n else 1 if 4 * missed >= n else 0

    def up(self) -> int:
        """Right first answers in a row a stair needs before it steps up: `params.up`, plus one or two while the
        learner is struggling anywhere, so a hard time in one kind slows the climb in every other one (the owner,
        2026-11-28: "if they are struggling in one area ... slow rate of increase in others so they are not
        overwhelmed"). A miss still steps down at once."""
        return self.params.up + self.struggling()

    def transferred(self, skill: str) -> bool:
        """Whether its transfer check has passed (`transfer.passed`)."""
        return passed(self.transfers.get(skill, []))

    def tell(self, t: Told) -> None:
        s = self.state(t.skill)
        s.p = TOLD_P[t.says]
        s.told = True
        self._spread(t.skill, t.says == "can")

    def _update(self, known: float, right: bool, options: int) -> float:
        slip, g, learn = self.params.slip, guess(options), self.params.learn
        if right:
            seen = known * (1 - slip) / (known * (1 - slip) + (1 - known) * g)
        else:
            seen = known * slip / (known * slip + (1 - known) * (1 - g))
        return seen + (1 - seen) * learn

    def _spread(self, skill: str, right: bool) -> None:
        p = self.p(skill)
        if right:
            for q in self.graph.before.get(skill, frozenset()):
                if not self.state(q).seen:
                    self.state(q).p = max(self.p(q), self.params.imply * p)
        else:
            for d in self.graph.after.get(skill, frozenset()):
                if not self.state(d).seen:
                    self.state(d).p = min(self.p(d), p)


def fold(
    events: Iterable[Event],
    g: Graph,
    params: Params | None = None,
    told: Iterable[Told] = (),
    *,
    step_counts: Mapping[str, int] | None = None,
) -> Knowledge:
    """The log folded oldest first; each override in `told` (those standing, `evidence.told_as_of`) is taken at its
    time, before an answer shown at the same moment."""
    k = Knowledge(g, params or Params(), step_counts=step_counts or {})
    pending = sorted(told, key=lambda t: (t.at, t.id))
    for e in ordered(events):
        while pending and pending[0].at <= e.presented_at:
            k.tell(pending.pop(0))
        k.observe(e)
    for t in pending:
        k.tell(t)
    return k


class StairParams(TypedDict, total=False):
    """The staircase's numbers an older policy replays with (`Params(**SLOW_STAIR)`)."""

    up: int
    down: int
    calm: int
    slow: float
    very_slow: float
    rushed: float
    two_tile_up: int


# The staircase before utility@9: up after three right in a row, down after two misses. Replay folds with it.
SLOW_STAIR: StairParams = {
    "up": 3,
    "down": 2,
    "calm": 0,
    "slow": 0.0,
    "very_slow": 0.0,
    "rushed": 1.0,
    "two_tile_up": 1,
}
# utility@9: every right answer up, every miss down, whatever happened in other kinds.
QUICK_STAIR: StairParams = {"calm": 0, "slow": 0.0, "very_slow": 0.0, "rushed": 1.0, "two_tile_up": 1}
# utility@10 to 12: the climb slowed by struggling anywhere, and no answer's time read.
CALM_STAIR: StairParams = {"slow": 0.0, "very_slow": 0.0, "rushed": 1.0, "two_tile_up": 1}
# utility@13 to 63: everything but the rushed mark, which no answer had before 0.128.0.
WHOLE_MISS: StairParams = {"rushed": 1.0, "two_tile_up": 1}
# utility@64: one right answer at two tiles still stepped up.
LUCKY_TAP: StairParams = {"two_tile_up": 1}


@dataclass(frozen=True)
class RoundShape:
    """What a round of one kind needs and offers, without building it: enough to predict and schedule."""

    mode: Mode
    version: int
    mechanic: Mechanic
    primary: str
    skills: tuple[str, ...]
    roles: tuple[tuple[str, str], ...]

    def options(self, choices: int, level: int | None = None) -> int:
        """How many answers a round of this kind offers, for the chance of a guess: none for a place round, and a
        Set the clock round's whole grid of times (24, 48 or 144, by its step) and a chart's every set of counts, never their
        `choices` (Codex on #79),
        so the engine, the simulated learners and the recorded attempts (`learners/store.py`) agree."""
        if self.mechanic in PLACE:
            return 0
        if self.mechanic is Mechanic.SET_CLOCK:
            return _clock_grid(self.mode, level)
        if self.mode in (Mode.FIND_COUNTRY, Mode.FIND_CONTINENT):
            return rounds.TEMPLATES[self.mode].most  # a map offers every region, whatever `choices` is
        if self.mechanic is Mechanic.BUILD_CHART:  # a chart offers every set of counts it can hold
            levels = rounds.TEMPLATES[self.mode].levels
            return helpers.builds_answer_set(self.mode, None if level is None else levels[level].top)
        if self.mechanic in (
            Mechanic.STAMP_GRID,
            Mechanic.MIX_PAINTS,
            Mechanic.STEP_PATTERN,
        ):  # every grid, pair or pattern the board can reach
            top = None if level is None else rounds.TEMPLATES[self.mode].levels[level].top
            if self.mechanic is Mechanic.STAMP_GRID:
                return helpers.mirror_answer_set(top)
            return (
                helpers.rhythm_answer_set(top)
                if self.mechanic is Mechanic.STEP_PATTERN
                else helpers.paints_answer_set(top)
            )
        if self.mode is Mode.TAP_BEAT:
            return 3  # steady, early or late, whatever `choices` or the step is
        if self.mode in (
            Mode.HEAR_HIGHER,
            Mode.HEAR_LOUDER,
        ):  # the sounds follow `choices` by hand, up to three (kinds/tones.py)
            return min(choices, 3) if level is None else min(rounds.TEMPLATES[self.mode].levels[level].choices, 3)
        return choices


_CLOCK_GRID_STEPS: dict[Mode, int] = {
    Mode.SET_HOURS: _timekeeping.STEPS["hours"],
    Mode.STATION_HOURS: _timekeeping.STEPS["hours"],
    Mode.SET_QUARTERS: _timekeeping.STEPS["quarters"],
    Mode.STATION_QUARTERS: _timekeeping.STEPS["quarters"],
    Mode.SET_FIVES: _timekeeping.STEPS["fives"],
    Mode.STATION_FIVES: _timekeeping.STEPS["fives"],
}


@cache
def _clock_grid(mode: Mode, level: int | None) -> int:
    """The times a Set the clock round's hands can show: pure 12 * 60 // step (no template build needed)."""
    del level
    return 12 * 60 // _CLOCK_GRID_STEPS[mode]


SHAPES: tuple[RoundShape, ...] = tuple(
    RoundShape(
        mode=t.mode,
        version=t.version,
        mechanic=t.mechanic,
        primary=next(s for s, r in t.skills if r.value == "primary"),
        skills=tuple(s for s, _ in t.skills),
        roles=tuple((s, r.value) for s, r in t.skills),
    )
    for t in rounds.TEMPLATES.values()
)
SHAPE = {s.mode: s for s in SHAPES}
_MODE_VALUES = frozenset(m.value for m in Mode)
