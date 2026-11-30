"""The step rule played by simulated learners: what a journey and its rule's numbers would do before anyone plays them.

Each of the engine's simulated learners (`engine/simulate.py`, the same hidden skills, slips and learning) first plays
a few sessions on Flashtap, chosen by the engine, so it has a log; then Flashtap makes its journey from that log
(`journey.make`) and the learner plays it through the rule's Python twin (`rule.Walk`) for a number of rounds,
answering and learning as it does on Flashtap. The report says how the rule moved: how many answers were right, how
often it stepped up or down, skipped, finished a topic, started again or showed a round again, and how far up the
steps the learners ended, by ability, so a change to the rule's numbers can be judged on many learners at once.
"""

import random
from collections.abc import Sequence
from datetime import timedelta

from pydantic import BaseModel

from flashtap import talk, voice
from flashtap.engine import simulate
from flashtap.engine.model import Graph, fold, graph
from flashtap.engine.policy import POLICY
from flashtap.learners.store import Move
from flashtap.player import journey
from flashtap.player.rule import Rule, Walk


class Group(BaseModel):
    """Learners of one ability band, means over them."""

    band: str  # "lower", "middle" or "higher": thirds of the simulated ability, never an age
    learners: int
    right: float  # share of first answers right
    step_ups: float
    step_downs: float
    skips: float
    topics_done: float
    restarts: float
    repeats: float
    height: float  # where the last round stood, as a share of its topic's steps (0 easiest, 1 top)
    learnt: float  # skills learnt while playing the journey


class Rehearsal(BaseModel):
    learners: int
    sessions_before: int
    rounds: int
    seed: int
    rule: Rule | None  # the numbers every learner played with, or None: each its own (`journey.rule_for`)
    groups: list[Group]


def walk(sim: simulate.Sim, j: journey.Journey, rounds: int, g: Graph, rule: Rule | None = None) -> dict[str, float]:
    """`sim` playing `j` for `rounds` rounds; what happened, counted."""
    topics, reviews = j.shapes()
    w = Walk(topics, reviews, rule or j.rule, j.seed)
    counts = dict.fromkeys(Move, 0.0)
    right = 0
    known = len(sim.known)
    height = 0.0
    for _ in range(rounds):
        play, moved = w.next()
        t = (j.reviews if play.review else j.topics)[play.topic]
        r = t.steps[[s.level for s in t.steps].index(play.step)].rounds[play.index]
        ok = simulate.answers(sim, r.mode, r.level)
        simulate.learns(sim, r.mode, g)
        right += ok
        top = len(t.shape().rounds) - 1
        height = play.step / top if top else 1.0
        for m in [*moved, *w.answer(ok)]:
            counts[m.kind] += 1
    return {
        "right": right / rounds,
        "step_ups": counts[Move.STEP_UP],
        "step_downs": counts[Move.STEP_DOWN],
        "skips": counts[Move.SKIP],
        "topics_done": counts[Move.TOPIC_DONE],
        "restarts": counts[Move.RESTART],
        "repeats": counts[Move.REPEAT],
        "height": height,
        "learnt": float(len(sim.known) - known),
    }


def _mean(rows: Sequence[dict[str, float]], key: str) -> float:
    return round(sum(r[key] for r in rows) / len(rows), 3) if rows else 0.0


def rehearse(
    learners: int = 30,
    sessions_before: int = 2,
    rounds: int = 60,
    seed: int = 1,
    rule: Rule | None = None,
    g: Graph | None = None,
) -> Rehearsal:
    """`learners` simulated learners, each after `sessions_before` sessions on Flashtap, playing their journey for
    `rounds` rounds, with `rule` for all of them or each with their own numbers."""
    g = g or graph()
    rng = random.Random(seed)
    rows: list[tuple[float, dict[str, float]]] = []
    for i in range(learners):
        sim = simulate.learner(i, g, rng)
        log = simulate.play(sim, g, sessions_before, POLICY)
        k = fold(log, g, POLICY.params)
        when = (log[-1].answered_at if log else simulate.START) + timedelta(days=1)
        j = journey.make(
            k,
            learner_id=sim.id,
            nickname="Fox",
            config=simulate.CONFIG,
            now=when,
            book=talk.Book(),
            manifest=voice.Manifest(),
            journey_id=f"{seed}:{sim.id}",
        )
        rows.append((sim.theta, walk(sim, j, rounds, g, rule)))
    rows.sort(key=lambda x: x[0])
    third = len(rows) / 3
    groups: list[Group] = []
    for n, band in enumerate(("lower", "middle", "higher")):
        part = [r for _, r in rows[round(n * third) : round((n + 1) * third)]]
        groups.append(
            Group(
                band=band,
                learners=len(part),
                right=_mean(part, "right"),
                step_ups=_mean(part, "step_ups"),
                step_downs=_mean(part, "step_downs"),
                skips=_mean(part, "skips"),
                topics_done=_mean(part, "topics_done"),
                restarts=_mean(part, "restarts"),
                repeats=_mean(part, "repeats"),
                height=_mean(part, "height"),
                learnt=_mean(part, "learnt"),
            )
        )
    return Rehearsal(
        learners=learners, sessions_before=sessions_before, rounds=rounds, seed=seed, rule=rule, groups=groups
    )


def describe(r: Rehearsal) -> list[str]:
    rule = "each learner's own numbers" if r.rule is None else f"one rule for all ({r.rule.model_dump()})"
    out = [
        f"{r.learners} simulated learners, {r.sessions_before} session(s) on Flashtap first, then {r.rounds} rounds"
        f" of their journey; {rule}, seed {r.seed}",
        "band     right  ups  downs  skips  done  restarts  repeats  height  learnt",
    ]
    for x in r.groups:
        out.append(
            f"{x.band:<8} {x.right:>5.0%} {x.step_ups:>4.1f} {x.step_downs:>6.1f} {x.skips:>6.1f} {x.topics_done:>5.1f}"
            f" {x.restarts:>9.1f} {x.repeats:>8.1f} {x.height:>7.0%} {x.learnt:>7.1f}"
        )
    return out
