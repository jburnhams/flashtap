"""Pickers compared on simulated learners who can say no (`flashtap engine compare`, docs/choosers.md).

`simulate` asks how much a policy teaches a learner who plays whatever is put in front of them. Here the learner has a
hidden willingness to play: it falls with misses and with time, a round can be refused, two refusals running end the
session, and a rest gives some back. What an easy round does to willingness is not known, so every comparison runs under
three settings (it restores, does nothing, or bores) and once with the engine's learner model wrong about the learners.

Every picker chooses from the same candidates: the engine's own eligibility rules, steps of difficulty, breaks and
session limits (`policy.decide`), so only the choice among open kinds of round differs. The pickers:

- `engine`: the engine's own draw.
- `uniform`: any open kind alike.
- `zpdes`: the learning-progress bandit of Clement et al. 2015 (JEDM 7(2)), with those candidates as its zone.
- `value`: the chance the learner accepts the round times how much the curriculum wants it (here the engine's learning
  terms), plus what the round does to the chance of the most wanted one next, with Thompson sampling over two logistic
  models (accept, first answer right) refitted each night, and a rest it may offer itself.
- `value-myopic`: `value` without the look at what comes next, to see what that term is for.
- `value-floor`: `value` choosing only among rounds the learner model thinks likely enough to go right (design D18:
  caution lives in the eligible set), whenever there is one.

The simulated willingness is an assumption written here, not something measured: a picker that wins only under one
setting has won nothing.
"""

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal, get_args

from pydantic import BaseModel

from flashtap import rounds
from flashtap.engine import simulate
from flashtap.engine.model import SHAPE, Graph, Knowledge, graph
from flashtap.engine.policy import POLICY, Action, Candidate, Past, Why, decide
from flashtap.learners.evidence import Event, SkillUse
from flashtap.mechanics import SEED_LIMIT, Mode

Picker = Literal["engine", "uniform", "zpdes", "value", "value-myopic", "value-floor"]
Setting = Literal["restores", "nothing", "bores", "misspecified"]
PICKERS: tuple[Picker, ...] = get_args(Picker)
SETTINGS: tuple[Setting, ...] = get_args(Setting)

# The simulated willingness, 0 to 1. All assumptions.
EASY_P = 0.8  # a round the learner would get right at least this often is easy to them
HARD_P = 0.6  # and below this it is hard: what the share of hard rounds counts
MISS, RIGHT, TIRED, REFUSED = -0.15, 0.03, -0.015, -0.08
RESTED = 0.25
EASY_EFFECT: dict[str, float] = {"restores": 0.12, "nothing": 0.0, "bores": -0.08, "misspecified": 0.12}
REFUSALS = 2  # running, after which the learner stops

# ZPDES (the paper gives the form but not these numbers, so they are chosen here)
Z_WINDOW, Z_BETA, Z_ETA, Z_GAMMA = 6, 0.8, 1.0, 0.2

# `value`
GAMMA = 0.9  # how much the round after counts
FLOOR = 0.6  # `value-floor`'s least predicted chance of a right first answer
RANDOM_SHARE, SHORTLIST = 0.1, 6  # a uniform slice among the most wanted, kept for measuring (design D2)
D_SCALE = 6.0  # the curriculum's learning terms over this, to put desirability on 0 to 1
FEATURES = (
    "bias",
    "p_right",
    "level",
    "misses",
    "refused",
    "position",
    "new",
    "known",
    "repetition",
    "switch",
    "easy_after_miss",
    "after_easy",
    "after_rest",
)
RIDGE = 1.0  # prior precision of each coefficient
PREFERENCE = 4.0  # and of a learner's own taste for a mechanic, in rounds' worth of evidence


# --- a small Bayesian logistic regression (Laplace), in plain Python: a dozen features need no numeric library ---


def _cholesky(a: Sequence[Sequence[float]]) -> list[list[float]]:
    n = len(a)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = a[i][j] - sum(low[i][k] * low[j][k] for k in range(j))
            low[i][j] = math.sqrt(max(s, 1e-9)) if i == j else s / low[j][j]
    return low


def _forward(low: Sequence[Sequence[float]], b: Sequence[float]) -> list[float]:
    y: list[float] = []
    for i, row in enumerate(low):
        y.append((b[i] - sum(row[k] * y[k] for k in range(i))) / row[i])
    return y


def _back(low: Sequence[Sequence[float]], y: Sequence[float]) -> list[float]:
    """Solves `low` transposed times x = y."""
    n = len(low)
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - sum(low[k][i] * x[k] for k in range(i + 1, n))) / low[i][i]
    return x


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


@dataclass
class Logistic:
    prior: list[float]
    mean: list[float] = field(default_factory=list[float])
    root: list[list[float]] = field(default_factory=list[list[float]])  # Cholesky of the posterior precision

    def __post_init__(self) -> None:
        n = len(self.prior)
        self.mean = self.mean or list(self.prior)
        self.root = self.root or [[math.sqrt(RIDGE) if i == j else 0.0 for j in range(n)] for i in range(n)]

    def fit(self, rows: Sequence[tuple[Sequence[float], bool]], steps: int = 3) -> None:
        """Newton steps from where the last night left it."""
        n = len(self.prior)
        for _ in range(steps):
            g = [RIDGE * (p - m) for p, m in zip(self.prior, self.mean, strict=True)]
            h = [[RIDGE if i == j else 0.0 for j in range(n)] for i in range(n)]
            for x, y in rows:
                p = sigmoid(dot(self.mean, x))
                w, r = p * (1 - p), y - p
                for i in range(n):
                    if x[i]:
                        g[i] += r * x[i]
                        wi, hi = w * x[i], h[i]
                        for j in range(i + 1):
                            hi[j] += wi * x[j]
            self.root = _cholesky(h)
            self.mean = [m + d for m, d in zip(self.mean, _back(self.root, _forward(self.root, g)), strict=True)]

    def draw(self, rng: random.Random) -> list[float]:
        z = [rng.gauss(0, 1) for _ in self.prior]
        return [m + d for m, d in zip(self.mean, _back(self.root, z), strict=True)]


# --- one learner's sessions ---


@dataclass
class State:
    """What a picker may know about the session so far: request-time only, never the hidden willingness."""

    misses: int = 0
    refused: int = 0
    rounds: int = 0
    after_easy: bool = False  # the last round was one they were very likely to get right, and they did
    after_rest: bool = False

    def right(self, easy: bool) -> "State":
        return State(0, self.refused, self.rounds + 1, after_easy=easy)

    def miss(self) -> "State":
        return State(self.misses + 1, self.refused, self.rounds + 1)

    def refuse(self) -> "State":
        return State(self.misses, self.refused + 1, self.rounds)

    def rest(self) -> "State":
        return State(0, self.refused, self.rounds, after_rest=True)


def features(c: Candidate, s: State, played: Sequence[Mode]) -> list[float]:
    cm = Mode(c.mode)
    steps = len(rounds.TEMPLATES[cm].levels)
    switch = bool(played) and SHAPE[played[-1]].mechanic is not SHAPE[cm].mechanic
    return [
        1.0,
        c.p_right,
        (c.level or 0) / (steps - 1) if steps > 1 else 0.0,
        min(s.misses, 3) / 3,
        min(s.refused, 2) / 2,
        s.rounds / simulate.CONFIG.max_rounds,
        float(c.action in (Why.PLACEMENT, Why.INTRODUCE)),
        float(c.action in (Why.CONSOLIDATE, Why.REVIEW)),
        c.repetition,
        float(switch),
        c.p_right if s.misses else 0.0,
        float(s.after_easy),
        float(s.after_rest),
    ]


def desirability(c: Candidate) -> float:
    """How much the curriculum wants this round now, 0 to 1: the engine's learning terms, none of its enjoyment,
    frustration or repetition, which are what the acceptance model is for."""
    w = POLICY.weights
    open_ = c.action in (Why.PLACEMENT, Why.INTRODUCE, Why.PRACTISE) and not c.breather
    raw = (
        w.learning * c.learning
        + w.information * c.information
        + w.retention * c.retention
        + w.diagnostic * c.diagnostic
        + w.misconception * c.misconception
        + w.transfer * (c.action is Why.TRANSFER)
        + (w.ahead if open_ else 0.0)
    )
    return min(1.0, max(0.05, raw / D_SCALE))


@dataclass
class Child:
    sim: simulate.Sim
    knowledge: Knowledge
    taste: dict[str, float]  # hidden: how much they like each mechanic
    weak: frozenset[str]  # hidden: mechanics they find harder than the learner model can know (misspecified only)
    log: random.Random  # the picker's own draws, apart from the learner's, so pickers meet the same learners
    # zpdes: a value and the last answers for each kind; value: what has been learnt of their taste
    zw: dict[Mode, float] = field(default_factory=dict[Mode, float])
    zh: dict[Mode, list[bool]] = field(default_factory=dict[Mode, list[bool]])
    liked: dict[str, float] = field(default_factory=dict[str, float])
    offers: list[tuple[str, list[float], bool]] = field(default_factory=list[tuple[str, list[float], bool]])


@dataclass
class Models:
    """`value`'s two outcome models, shared by every learner and refitted each night (design D24)."""

    accept: Logistic = field(default_factory=lambda: Logistic([1.5] + [0.0] * (len(FEATURES) - 1)))
    right: Logistic = field(default_factory=lambda: Logistic([-1.0, 2.5] + [0.0] * (len(FEATURES) - 2)))
    accepted: list[tuple[list[float], bool]] = field(default_factory=list[tuple[list[float], bool]])
    answered: list[tuple[list[float], bool]] = field(default_factory=list[tuple[list[float], bool]])

    def night(self, children: Sequence[Child]) -> None:
        self.accept.fit(self.accepted)
        self.right.fit(self.answered)
        for c in children:
            by: dict[str, tuple[float, float]] = {}
            for mechanic, x, took in c.offers:
                p = sigmoid(dot(self.accept.mean, x))
                r, w = by.get(mechanic, (0.0, 0.0))
                by[mechanic] = (r + took - p, w + p * (1 - p))
            c.liked = {m: r / (w + PREFERENCE) for m, (r, w) in by.items()}


def choose_value(
    child: Child,
    pool: Sequence[Candidate],
    s: State,
    played: Sequence[Mode],
    m: Models,
    look: bool,
    rest: bool,
    refusals: int = 0,
) -> Candidate | None:
    """The round `value` picks, or None to offer a rest."""
    accept, right = m.accept.draw(child.log), m.right.draw(child.log)
    wanted = {c.mode: desirability(c) for c in pool}
    if child.log.random() < RANDOM_SHARE:
        top = sorted(pool, key=lambda c: (-wanted[c.mode], c.mode))[:SHORTLIST]
        return child.log.choice(top)

    def p_accept(c: Candidate, at: State, before: Sequence[Mode]) -> float:
        z = dot(accept, features(c, at, before))
        return sigmoid(z + child.liked.get(SHAPE[Mode(c.mode)].mechanic.value, 0.0))

    target = max(pool, key=lambda c: (wanted[c.mode], c.mode))

    def ready(at: State, before: Sequence[Mode]) -> float:  # the design's potential: the chance the most wanted
        return p_accept(target, at, before) * wanted[target.mode]  # round would be played from there

    # A refusal that would end the session leads nowhere.
    refused = ready(s.refuse(), played) if refusals + 1 < REFUSALS else 0.0

    def score(c: Candidate) -> float:
        a = p_accept(c, s, played)
        now = a * wanted[c.mode]
        if not look:
            return now
        p = sigmoid(dot(right, features(c, s, played)))
        easy = c.p_right >= EASY_P
        then = [*played, Mode(c.mode)]  # what comes next follows this round, so a change of mechanic is counted from it
        hit, miss = ready(s.right(easy), then), ready(s.miss(), then)
        return now + GAMMA * (a * (p * hit + (1 - p) * miss) + (1 - a) * refused)

    best = max(pool, key=lambda c: (score(c), c.mode))
    if look and rest and GAMMA * ready(s.rest(), played) > score(best):
        return None
    return best


def _zpdes(child: Child, pool: Sequence[Candidate]) -> Candidate:
    w = [child.zw.get(Mode(c.mode), 1.0) for c in pool]
    total = sum(w)
    p = [(1 - Z_GAMMA) * (x / total if total else 1 / len(pool)) + Z_GAMMA / len(pool) for x in w]
    return child.log.choices(pool, weights=p)[0]


def _progress(child: Child, mode: Mode, right: bool) -> None:
    """ZPDES's reward: the share right in the latest half of the window less the share in the half before."""
    h = child.zh.setdefault(mode, [])
    h.append(right)
    del h[:-Z_WINDOW]
    if len(h) == Z_WINDOW:
        half = Z_WINDOW // 2
        reward = (sum(h[half:]) - sum(h[:half])) / half
        child.zw[mode] = max(0.05, Z_BETA * child.zw.get(mode, 1.0) + Z_ETA * reward)


def chance(child: Child, mode: Mode, level: int | None) -> float:
    """The true chance of a right first answer (`simulate.answers`, which the learner model only estimates)."""
    shape = SHAPE[mode]
    choices = simulate.CONFIG.choices if level is None else rounds.TEMPLATES[mode].levels[level].choices
    if set(shape.skills) <= child.sim.known:
        p = (1 - child.sim.slip) * (1 - simulate.STEP_COST * (level or 0))
    else:
        p = simulate.guess(shape.options(choices, level))
    return p * 0.6 if shape.mechanic.value in child.weak else p


class Tally(BaseModel):
    sessions: int = 0
    stopped: int = 0  # sessions the learner ended by refusing
    offered: int = 0
    refused: int = 0
    played: int = 0
    hard: int = 0  # played rounds they had under `HARD_P` of getting right
    repeats: int = 0  # played rounds of the same kind as the one before
    rests: int = 0  # rests the picker offered of its own


def session(child: Child, picker: Picker, setting: Setting, n: int, day: int, m: Models, t: Tally) -> None:
    from flashtap.engine.policy import kept

    sim = child.sim
    rng = sim.rng
    sid = f"{sim.id}-s{n}"
    now = simulate.START + timedelta(days=day, minutes=rng.randrange(0, 120))
    will = min(1.0, max(0.3, rng.gauss(0.8, 0.1)))
    started = now
    s = State()
    decisions: list[tuple[Action, Mode | None]] = []
    answered: list[tuple[Mode, bool]] = []
    eased: list[bool] = []
    played: list[Mode] = []
    refusals = 0
    t.sessions += 1
    seq = -1
    pol = kept("utility@61") if POLICY.version >= 62 else POLICY
    while True:
        seq += 1
        past = Past(started=started, decisions=list(decisions), answers=list(answered), eased=list(eased))
        c = decide(child.knowledge, past, simulate.CONFIG, f"{sid}:{seq}", now, pol)
        if c.action is Action.END:
            return
        pick: Candidate | None = None  # None: a rest, the engine's own (due or after misses) or one `value` offers
        if c.action is not Action.BREAK and c.mode is not None:
            pool = [x for x in c.candidates if x.probability > 0]
            if picker == "engine":
                pick = next(x for x in pool if x.mode == c.mode)
            elif picker == "uniform":
                pick = child.log.choice(pool)
            elif picker == "zpdes":
                pick = _zpdes(child, pool)
            else:
                if picker == "value-floor":
                    pool = [x for x in pool if x.p_right >= FLOOR] or pool
                just_rested = bool(decisions) and decisions[-1][0] is Action.BREAK
                rest = bool(played) and not just_rested
                pick = choose_value(child, pool, s, played, m, picker != "value-myopic", rest, refusals)
            t.rests += pick is None
        if pick is None:
            decisions.append((Action.BREAK, None))
            will, s, now = min(1.0, will + RESTED), s.rest(), now + timedelta(minutes=1)
            continue

        pick_mode = Mode(pick.mode)
        shape = SHAPE[pick_mode]
        mechanic = shape.mechanic.value
        level = pick.level
        p = chance(child, pick_mode, level)
        x = features(pick, s, played)
        same = bool(played) and played[-1] is pick_mode
        # Willing or not: their state, their taste for the mechanic, and a third of the same thing is less welcome.
        take = rng.random() < sigmoid(-1.5 + 5 * will + child.taste[mechanic] - (0.6 if same else 0.0))
        t.offered += 1
        m.accepted.append((x, take))
        child.offers.append((mechanic, x, take))
        now += timedelta(seconds=rng.randrange(15, 40))
        if not take:
            t.refused += 1
            refusals += 1
            will, s = max(0.0, will + REFUSED), s.refuse()
            decisions.append((Action.ROUND, None))
            if refusals >= REFUSALS:
                t.stopped += 1
                return
            continue
        refusals = 0
        right = rng.random() < p
        easy = p >= EASY_P
        t.played += 1
        t.hard += p < HARD_P
        t.repeats += same
        m.answered.append((x, right))
        _progress(child, pick_mode, right)
        will += TIRED + (RIGHT if right else MISS) + (EASY_EFFECT[setting] if easy and right else 0.0)
        will = min(1.0, max(0.0, will))
        s = s.right(pick.p_right >= EASY_P) if right else s.miss()
        decisions.append((Action.ROUND, pick_mode))
        eased.append(pick.breather or pick.level == 0)
        answered.append((pick_mode, right))
        played.append(pick_mode)
        choices = simulate.CONFIG.choices if level is None else rounds.TEMPLATES[pick_mode].levels[level].choices
        child.knowledge.observe(
            Event(
                event_id=f"{rng.getrandbits(128):032x}",
                session_id=sid,
                mode=pick.mode,
                version=shape.version,
                choices=choices,
                content=rounds.content_of(pick_mode),
                seed=rng.randrange(SEED_LIMIT),
                level=level,
                mechanic=mechanic,
                options=shape.options(choices, level),
                skills=[SkillUse(skill=k, role=r) for k, r in shape.roles],
                asked="next",
                presented_at=now,
                answered_at=now + timedelta(seconds=rng.randrange(3, 15)),
                first_answer={},
                first_correct=right,
                tries=1 if right else 2,
                outcome="right",
            )
        )
        simulate.learns(sim, pick_mode, child.knowledge.graph)


def children(learners: int, seed: int, setting: Setting, g: Graph) -> list[Child]:
    rng = random.Random(seed)
    mechanics = sorted({s.mechanic.value for s in simulate.PRACTICE})
    out: list[Child] = []
    for i in range(learners):
        sim = simulate.learner(i, g, rng)
        own = random.Random(rng.getrandbits(64))
        weak: frozenset[str] = frozenset()
        if setting == "misspecified":  # careless, slow to learn, and bad at two mechanics: none of it modelled
            sim.slip = own.uniform(0.18, 0.3)
            sim.learn /= 2
            weak = frozenset(own.sample(mechanics, 2))
        out.append(
            Child(
                sim=sim,
                knowledge=Knowledge(g, POLICY.params),
                taste={k: own.gauss(0, 0.8) for k in mechanics},
                weak=weak,
                log=random.Random(f"{seed}:{i}:picker"),
            )
        )
    return out


class Result(BaseModel):
    picker: Picker
    setting: Setting
    seed: int
    learners: int
    sessions: int
    known_before: float
    known_after: float
    gain: float  # skills truly known at the end less at the start, mean over learners
    rounds: float  # played, per session
    refused: float  # share of rounds offered
    hard: float  # share of rounds played
    repeats: float  # share of rounds played
    stopped: float  # share of sessions
    rests: float  # offered by the picker, per session


def compare(
    picker: Picker, setting: Setting, learners: int = 60, sessions: int = 8, seed: int = 1, g: Graph | None = None
) -> Result:
    """One picker under one setting: the learners play a session each, the night's refit runs, and so on."""
    if learners < 1 or sessions < 1:
        raise ValueError("a comparison needs at least 1 learner and 1 session")
    g = g or graph()
    cs = children(learners, seed, setting, g)
    before = sum(len(c.sim.known) for c in cs) / learners
    m, t = Models(), Tally()
    day = 0
    for n in range(sessions):
        for c in cs:
            session(c, picker, setting, n, day, m, t)
        gap = cs[0].sim.rng.randrange(1, 4) if cs else 1
        for c in cs:
            for k in sorted(c.sim.known):
                if c.sim.rng.random() < 1 - math.exp(-0.01 * gap):
                    c.sim.known.discard(k)
        day += gap
        if picker.startswith("value"):
            m.night(cs)
    after = sum(len(c.sim.known) for c in cs) / learners
    return Result(
        picker=picker,
        setting=setting,
        seed=seed,
        learners=learners,
        sessions=sessions,
        known_before=round(before, 3),
        known_after=round(after, 3),
        gain=round(after - before, 3),
        rounds=round(t.played / t.sessions, 2),
        refused=round(t.refused / max(1, t.offered), 4),
        hard=round(t.hard / max(1, t.played), 4),
        repeats=round(t.repeats / max(1, t.played), 4),
        stopped=round(t.stopped / t.sessions, 4),
        rests=round(t.rests / t.sessions, 3),
    )


def table(results: Sequence[Result]) -> list[str]:
    """One line a picker and setting, each number the mean over the seeds run."""
    lines = [
        f"{'setting':<13}{'picker':<14}{'seeds':>5}{'gain':>7}{'rounds':>8}{'refused':>9}{'hard':>7}"
        f"{'repeats':>9}{'stopped':>9}{'rests':>7}"
    ]
    for setting in SETTINGS:
        for picker in PICKERS:
            rs = [r for r in results if r.setting == setting and r.picker == picker]
            if not rs:
                continue
            n = len(rs)
            lines.append(
                f"{setting:<13}{picker:<14}{n:>5}{sum(r.gain for r in rs) / n:>7.2f}{sum(r.rounds for r in rs) / n:>8.1f}"
                f"{sum(r.refused for r in rs) / n:>9.1%}{sum(r.hard for r in rs) / n:>7.1%}"
                f"{sum(r.repeats for r in rs) / n:>9.1%}{sum(r.stopped for r in rs) / n:>9.1%}"
                f"{sum(r.rests for r in rs) / n:>7.2f}"
            )
    return lines
