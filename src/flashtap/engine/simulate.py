"""Simulated learners (spec §16, "synthetic learner simulation"): the plan's exit test for the adaptive engine, run
before any real child has played, and a way to see what a change to the engine does.

A simulated learner has a hidden set of skills it knows. Its start follows the skill graph: a skill can be known only
when its strong prerequisites are, and deeper skills are less likely, more so for a learner of lower ability `theta`
(drawn per learner; nothing here is an age). It answers a round right with chance 1 - slip when it knows every skill
the round names, less `STEP_COST` for each step of difficulty above the easiest (a bigger number range or more to
choose from trips up even a learner who knows the skill), else with the round's chance of a lucky answer. After a round it may learn the round's primary skill,
if it knows that skill's prerequisites, at its own learning rate; between sessions it forgets a little.

`run` plays each learner through `sessions` sessions chosen by a policy (the engine's, or uniform at random for
comparison), one to three days apart, logging events exactly as the server would. `report` then splits the learners,
fits every predictor on the first 70% and scores them on the rest, and says how many skills the learners came to know
under each policy. Everything is drawn from one seed, so a report is reproducible.
"""

import math
import random
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from pydantic import BaseModel

from flashtap import rounds
from flashtap.engine import learned
from flashtap.engine.evaluate import Fitted, Score, fit, scores
from flashtap.engine.features import Learned, prior
from flashtap.engine.model import SHAPE, SHAPES, Graph, Knowledge, graph, guess
from flashtap.engine.policy import EASY, POLICY, Action, Candidate, Config, Past, Policy, decide, kept
from flashtap.learners.evidence import Event, SkillUse
from flashtap.mechanics import SEED_LIMIT, Mode

if TYPE_CHECKING:
    from collections.abc import Mapping

    from flashtap.templates.runtime import RuntimeTemplate

START = datetime(2026, 1, 5, 16, 0, tzinfo=UTC)
STEP_COST = 0.06  # the share of right answers a knowing learner loses per step of difficulty
CONFIG = Config(choices=4, tries=0)
PRACTICE = tuple(s for s in SHAPES if s.mode in rounds.ENABLED_PRACTICE)  # what Mixed plays


@dataclass
class Sim:
    id: str
    theta: float
    known: set[str]
    learn: float
    slip: float
    rng: random.Random = field(repr=False)


def learner(i: int, g: Graph, rng: random.Random) -> Sim:
    theta = rng.gauss(0, 1)
    known: set[str] = set()
    for s in sorted(g.skills, key=lambda s: (g.depth(s), s)):
        chance = 1 / (1 + math.exp(-(1.5 * theta + 1.0 - 1.0 * g.depth(s))))
        if g.before[s] <= known and rng.random() < chance:
            known.add(s)
    return Sim(
        id=f"sim{i:04d}",
        theta=theta,
        known=known,
        learn=min(0.5, 0.18 * math.exp(0.4 * theta)),
        slip=rng.uniform(0.03, 0.12),
        rng=random.Random(rng.getrandbits(64)),
    )


def answers(sim: Sim, mode: Mode, level: int | None) -> bool:
    """A first answer from `sim` to a round of `mode` at step `level`: right with chance 1 - slip, less `STEP_COST` a
    step, when it knows every skill the round names, else by luck. Shared with the player's rehearsal
    (player/rehearse.py), so both players are played by the same learners."""
    shape = SHAPE[mode]
    choices = CONFIG.choices if level is None else rounds.TEMPLATES[mode].levels[level].choices
    knowing = (1 - sim.slip) * (1 - STEP_COST * (level or 0))
    return sim.rng.random() < (knowing if set(shape.skills) <= sim.known else guess(shape.options(choices, level)))


def learns(sim: Sim, mode: Mode, g: Graph) -> None:
    """After a round, `sim` may learn what it asks, its primary skill most, if it knows those skills' prerequisites."""
    for skill, role in SHAPE[mode].roles:
        rate = sim.learn if role == "primary" else sim.learn / 2
        if skill not in sim.known and g.before[skill] <= sim.known and sim.rng.random() < rate:
            sim.known.add(skill)


def _uniform(key: str) -> tuple[Mode, int]:
    rng = random.Random(key)
    return rng.choice(PRACTICE).mode, rng.randrange(SEED_LIMIT)


@dataclass
class Trace:
    """What a fit needs from a simulated learner's decisions: each round's candidates and their features, the
    attempt it became, and how many skills the learner truly knew before each attempt and after the last."""

    decisions: list[tuple[int, list[Candidate], dict[str, dict[str, float]], Mode, str]] = field(
        default_factory=list[tuple[int, list[Candidate], dict[str, dict[str, float]], Mode, str]]
    )
    known: list[int] = field(default_factory=list[int])
    learning: dict[str, float] = field(default_factory=lambda: prior(asdict(POLICY.weights)))  # the weights played

    def rows(self, horizon: int, totals: Sequence[float] | None = None) -> list[learned.Row]:
        """Rows whose reward is the skills truly learnt over `horizon` answers, the truth the proxy stands for; or,
        given `totals` (`learned.progress` of the log), the proxy itself, as a real fit measures it."""
        known = list(totals) if totals is not None else [float(k) for k in self.known]
        out: list[learned.Row] = []
        for i, cands, seen, mode, group in self.decisions:
            if i + horizon < len(known):
                r = learned.row(group, cands, seen, mode, known[i + horizon] - known[i], self.learning)
                if r is not None:
                    out.append(r)
        return out


def _offline_policy(policy: Policy, templates: "Mapping[str, RuntimeTemplate] | None") -> Policy:
    """Use `utility@61` over `SHAPE` when simulating offline without a populated DB template catalog."""
    if policy.version >= 62 and templates is None:
        return kept("utility@61")
    return policy


def play(
    sim: Sim,
    g: Graph,
    sessions: int,
    policy: Policy | None,
    fit: Learned | None = None,
    trace: Trace | None = None,
    *,
    templates: "Mapping[str, RuntimeTemplate] | None" = None,
) -> list[Event]:
    """One learner's whole log under `policy` (None: a kind of round uniformly at random, as Mixed plays), with
    `fit`'s learned weights if given; `trace`, if given, collects what a fit needs."""
    rng = sim.rng
    config = CONFIG.model_copy(update={"fit": fit})
    if trace is not None and fit is not None:
        trace.learning = dict(fit.weights)
    effective_policy = _offline_policy(policy, templates) if policy is not None else None
    k = Knowledge(
        g, (effective_policy or POLICY).params
    )  # an older version scored with its own staircase (Codex on #75)
    log: list[Event] = []
    day = START
    for n in range(sessions):
        sid = f"{sim.id}-s{n}"
        now = day + timedelta(minutes=rng.randrange(0, 120))
        past = Past(started=now)
        decisions: list[tuple[Action, Mode | None]] = []
        answered: list[tuple[Mode, bool]] = []
        eased: list[bool] = []  # per round played, whether it was not a stretch (utility@13's mix)
        seq = -1
        while True:  # the policy ends every session: at most max_rounds rounds, never two breaks running
            seq += 1
            past = Past(started=past.started, decisions=list(decisions), answers=list(answered), eased=list(eased))
            easy = False
            if effective_policy is not None:
                seen: dict[str, dict[str, float]] | None = {} if trace is not None else None
                c = decide(k, past, config, f"{sid}:{seq}", now, effective_policy, seen=seen, templates=templates)
                action, mode_str, seed, level = c.action, c.mode, c.seed, c.level
                mode: Mode | None = Mode(mode_str) if mode_str is not None else None
                easy = bool(set(c.rationale) & EASY) or c.level == 0  # as Logged.eased
                if trace is not None and seen is not None and action is Action.ROUND and mode is not None:
                    trace.decisions.append((len(log), c.candidates, seen, mode, sid))
            else:
                action, (mode, seed), level = Action.ROUND, _uniform(f"{sid}:{seq}"), None
                if len(past.rounds()) >= CONFIG.max_rounds:
                    action, mode = Action.END, None
            decisions.append((action, mode))
            if action is Action.END:
                break
            if action is Action.BREAK or mode is None or seed is None:
                now += timedelta(minutes=1)
                continue
            eased.append(easy)
            shape = SHAPE[mode]
            choices = CONFIG.choices if level is None else rounds.TEMPLATES[mode].levels[level].choices
            options = shape.options(choices, level)
            right = answers(sim, mode, level)
            if trace is not None:
                trace.known.append(len(sim.known))
            e = Event(
                event_id=f"{rng.getrandbits(128):032x}",
                session_id=sid,
                mode=mode.value,
                version=shape.version,
                choices=choices,
                content=rounds.content_of(mode),
                seed=seed,
                level=level,
                mechanic=shape.mechanic.value,
                options=options,
                skills=[SkillUse(skill=s, role=r) for s, r in shape.roles],
                asked="mixed" if policy is None else "next",
                presented_at=now,
                answered_at=now + timedelta(seconds=rng.randrange(3, 15)),
                first_answer={},
                first_correct=right,
                tries=1 if right else 2,
                outcome="right",
            )
            log.append(e)
            k.observe(e)
            answered.append((mode, right))
            learns(sim, mode, g)
            now += timedelta(seconds=rng.randrange(15, 40))
        gap = rng.randrange(1, 4)
        for s in sorted(sim.known):
            if rng.random() < 1 - math.exp(-0.01 * gap):
                sim.known.discard(s)
        day += timedelta(days=gap)
    if trace is not None:
        trace.known.append(len(sim.known))
    return log


class Gain(BaseModel):
    policy: str
    known_before: float  # skills known at the start, mean over learners
    known_after: float


class SimReport(BaseModel):
    seed: int
    learners: int
    sessions: int
    trained_on: int
    held_out: int
    attempts: int
    fitted: str
    scores: list[Score]  # on the held-out learners, best first
    beats_rule: bool  # the engine's model predicts held-out answers better than the rule baseline
    gains: list[Gain]


def report(learners: int = 200, sessions: int = 6, seed: int = 1, g: Graph | None = None) -> SimReport:
    if learners < 4:
        raise ValueError("a simulation needs at least 4 learners, to hold some out")
    g = g or graph()
    gains: list[Gain] = []
    logs: list[list[Event]] = []
    for policy in (POLICY, None):
        rng = random.Random(seed)  # the same learners under each policy
        sims = [learner(i, g, rng) for i in range(learners)]
        before = sum(len(s.known) for s in sims) / learners
        played = [play(s, g, sessions, policy) for s in sims]
        name = "random" if policy is None else policy.id
        gains.append(
            Gain(
                policy=name,
                known_before=round(before, 3),
                known_after=round(sum(len(s.known) for s in sims) / learners, 3),
            )
        )
        if policy is not None:
            logs = played
    cut = int(learners * 0.7)
    train, held = logs[:cut], logs[cut:]
    f: Fitted = fit(train, g)
    s = scores(held, g, f)
    by = {x.model: x for x in s}
    return SimReport(
        seed=seed,
        learners=learners,
        sessions=sessions,
        trained_on=len(train),
        held_out=len(held),
        attempts=sum(len(x) for x in logs),
        fitted=f"engine {f.engine.label()}; bkt {f.bkt.label()}; rule window {f.window}; average alpha {f.alpha:g}",
        scores=s,
        beats_rule=by["engine"].log_loss < by["rule"].log_loss,
        gains=gains,
    )


def describe(r: SimReport) -> Sequence[str]:
    lines = [
        f"{r.learners} simulated learners, {r.sessions} sessions each, seed {r.seed}: {r.attempts} attempts",
        f"fitted on {r.trained_on} learners ({r.fitted}); scored on {r.held_out} held out:",
    ]
    lines += [f"  {s.model:<7} log loss {s.log_loss:.4f}  Brier {s.brier:.4f}  ({s.description})" for s in r.scores]
    lines += [
        f"  skills known under the {x.policy} policy: {x.known_before:.2f} before, {x.known_after:.2f} after"
        for x in r.gains
    ]
    lines.append(
        "the engine's model beats the rule baseline"
        if r.beats_rule
        else "the engine's model does NOT beat the rule baseline"
    )
    return lines


def playoff(
    fit: Learned, learners: int = 100, sessions: int = 6, seed: int = 7, g: Graph | None = None
) -> learned.PlayOff:
    """The same fresh simulated learners played under the hand-set weights and under `fit`'s."""
    g = g or graph()
    known: list[float] = []
    before = 0.0
    for weights in (None, fit):
        rng = random.Random(seed)
        sims = [learner(100_000 + i, g, rng) for i in range(learners)]
        before = sum(len(s.known) for s in sims) / learners
        for s in sims:
            play(s, g, sessions, POLICY, weights)
        known.append(sum(len(s.known) for s in sims) / learners)
    return learned.PlayOff(
        learners=learners,
        sessions=sessions,
        before=round(before, 3),
        hand=round(known[0], 3),
        learned=round(known[1], 3),
    )


def guard(f: learned.Fitted, learners: int = 100, sessions: int = 6, seed: int = 7) -> learned.Fitted:
    """A fit that passed its offline check, played off on simulated learners before it is served: the check scores
    the next few answers only, and a fit that does better there can still teach less over a whole run of sessions
    (on simulated learners a fit to one answer's progress passed its check and learnt less, docs/learned-policy.md).
    It is served only if they learn as much or more with it. Simulated learners are a model, so this catches a fit
    that is wrong in a way the model shares, not every way a fit can be wrong."""
    learnt = f.learned()
    if learnt is None:
        return f
    p = playoff(learnt, learners, sessions, seed)
    if p.learned < p.hand:
        why = (
            f"it passed its check, but simulated learners learnt less with it ({p.learned:g} skills against {p.hand:g})"
        )
        return f.model_copy(update={"playoff": p, "passed": False, "reason": why})
    return f.model_copy(update={"playoff": p, "reason": f"{f.reason}; simulated learners learnt as much or more"})


class LearnedReport(BaseModel):
    """The learned weights tried on simulated learners: fitted from one group's decisions under the hand-set weights
    (with the engine's estimate of progress as the reward, as a real fit has, or with the skills they truly learnt),
    checked offline as the server would check a real fit, then played against the hand-set weights on a fresh group,
    which is what the server's play-off does too (`guard`)."""

    seed: int
    proxy: bool
    learners: int
    sessions: int
    fitted: learned.Fitted  # as a real fit would be judged on its offline check (without the play-off)
    gains: list[Gain]  # on the fresh learners: the hand-set weights, then the learned ones


def learned_report(
    learners: int = 200,
    sessions: int = 6,
    seed: int = 1,
    horizon: int = learned.HORIZON,
    strength: float = learned.STRENGTH,
    g: Graph | None = None,
    proxy: bool = True,
) -> LearnedReport:
    """`proxy`: fit to the engine's estimate of progress, as a real fit is, instead of the skills truly learnt."""
    g = g or graph()
    rng = random.Random(seed)
    trace_rows: list[learned.Row] = []
    for i in range(learners):
        t = Trace()
        log = play(learner(i, g, rng), g, sessions, POLICY, trace=t)
        trace_rows += t.rows(horizon, learned.progress(log, g)[1] if proxy else None)
    f = learned.make(trace_rows, START, horizon, strength)
    # Played with the fit on every row whatever the check said: the simulation is where to see what it would do.
    model = learned.fit(trace_rows, f.prior, strength)
    fit = Learned(id=f.id, weights=model.weights()) if model is not None else Learned(id=f.id, weights=f.prior)
    p = playoff(fit, learners, sessions, seed + 1, g)
    gains = [
        Gain(policy=f"{POLICY.id} hand-set", known_before=p.before, known_after=p.hand),
        Gain(policy=f"{POLICY.id} learned", known_before=p.before, known_after=p.learned),
    ]
    return LearnedReport(seed=seed, proxy=proxy, learners=learners, sessions=sessions, fitted=f, gains=gains)


def describe_learned(r: LearnedReport) -> Sequence[str]:
    reward = "the engine's estimate of progress" if r.proxy else "skills truly learnt"
    lines = [f"{r.learners} simulated learners, {r.sessions} sessions each, seed {r.seed}; reward: {reward}"]
    lines += [f"  {x}" for x in learned.describe(r.fitted)]
    lines += [
        f"  {r.learners} fresh learners under {x.policy}: {x.known_before:.2f} skills known before, {x.known_after:.2f} after"
        for x in r.gains
    ]
    return lines
