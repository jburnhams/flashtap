"""The learned part of the scheduler (from `utility@14`): weights for every feature of a candidate (`features.py`),
fitted to how much the learner progressed after the rounds the scheduler chose, starting from the hand-set weights
and moving from them only as far as the evidence says, and served only once an offline check says they would do better.

The owner asked for "a model for which questions get asked each time, taking loads of features into account and
predicting what's best for overall learning progress". Real answers are few, so the design is one that is safe with
little data and improves with more:

1. **Progress, the thing predicted.** A round's reward is how much the learner's knowledge grew from just before it to
   `horizon` answers later: the sum, over every skill, of the engine's estimate that it is known (`model.Knowledge`,
   folded from the learner's own answers only, never a grown-up's override, which is not the learner's progress). The
   horizon is what keeps this from rewarding easy rounds: a right answer to something already known moves the sum
   hardly at all, and an answer that was luck is undone by the misses after it. It is still the engine's own estimate,
   so it is a proxy; on simulated learners (`simulate.learned_report`) the reward is the skills they truly came to know,
   which checks the method against the truth the proxy stands for.
2. **A linear model of progress** over every feature, fitted by ridge regression towards the hand-set weights: the
   prior is the hand-set learning terms scaled to the reward's units (`scale`, the one number linking the two, fitted
   first), and each feature's pull back to it counts as `strength` decisions' worth of evidence. With no data the fit
   is the hand-set weights; with a little it moves a little. Written in plain Python (a 28-term solve; no numpy).
3. **An offline check before any fit is served** (spec §14: "unbiased offline evaluation of another policy"): every
   logged decision has every candidate's chance of being picked, so the policy a fit would make can be scored on
   decisions it did not make. Fitted on the earlier 70% of the decisions and scored on the latest 30% by doubly robust
   estimation (the model's prediction for every candidate, corrected by the reward seen for the one picked, weighed by
   how much likelier the new policy was to pick it), against what the played decisions earned. It passes when the
   estimated gain is above zero, with enough held-out decisions and enough effective ones; the owner chose the likely
   gain over a bootstrap lower bound above zero (2026-11-29), which refused every fit on simulated learners, the ones
   that helped too, and would have kept the hand-set weights for weeks of real play. The bound is still reported. Then
   the weights fitted on every decision go to the play-off (`simulate.guard`) and, past it, are served. Otherwise the
   server keeps the hand-set weights.
4. **What it cannot change.** The fit weighs only the learning terms; enjoyment, frustration and repetition stay
   hand-set, the limits, guards and set-asides stay rules, and exploration (tau, epsilon) stays as it is, so the log
   keeps the chances the next check needs.

`flashtap engine fit` makes a fit from the learner records and writes it beside the settings (`PATH`); the server
puts the latest that passed into each new session's settings (`serving`, `policy.Config.fit`), so a replay decides
with the same weights. A choice of two is left out of both the fit and the check: the learner picked its round, not
the draw.
"""

import json
import math
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

from flashtap.engine.features import FEATURES, HAND, STATE, Learned, prior, score
from flashtap.engine.model import Graph, Knowledge, Params
from flashtap.engine.policy import (
    BALANCE_FROM,
    LEARNED_FROM,
    POLICY,
    REPLAYS,
    Action,
    Candidate,
    Config,
    Logged,
    Policy,
    area,
    kept,
)
from flashtap.engine.replay import remade_exactly, remake
from flashtap.learners.engagement import Rated
from flashtap.learners.evidence import Event, Told, ordered

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from flashtap.templates.runtime import RuntimeTemplate

HORIZON = 10  # answers after a round over which its progress is measured: about half a session
STRENGTH = 200.0  # decisions' worth of evidence the hand-set weights count as, per feature
TRAIN = 0.7  # the earlier share of decisions a fit is checked from; the rest are what it is checked on
MIN_ROWS = 200  # decisions with a measured progress before a fit is tried at all
MIN_HELD = 60  # held-out decisions the check needs
MIN_EFFECTIVE = 20.0  # and their effective number under the new policy's weighting (Kish): a check on a few is luck
BOOTSTRAP = 400  # resamples of sessions for the gain's lower bound
LOWER = 0.05  # the bound's quantile, reported beside the gain (the check passes on the gain itself)
HOLD = 1e6  # how much more firmly the hand-set learning terms are held than the rest
PATH = "engine-fit.json"  # beside the settings (strata-python's home)


@dataclass(frozen=True)
class Row:
    """One decision as a fit reads it: each eligible candidate's features, its utility less the learning terms it was
    weighed with (`rests`: enjoyment, frustration and repetition), its chance of being picked, which one was, and the
    progress after it. `group` (the session) is what the check resamples. The learning terms are taken off as the
    decision weighed them, the hand-set ones or a served fit's, so a check puts the new fit's in their place exactly as
    the live policy would (Codex on #76)."""

    group: str
    xs: tuple[Mapping[str, float], ...]
    rests: tuple[float, ...]
    chances: tuple[float, ...]
    picked: int
    reward: float
    at: datetime | None = None  # when it was made: a fit across learners is checked on the latest, whoever made them
    areas: tuple[str, ...] = ()  # each candidate's area, for utility@17's uniform share (none: every kind alike)


class Check(BaseModel):
    """The offline check: what the played decisions earned and what the fit's policy would have, on held-out ones."""

    held_out: int
    logged: float  # mean progress after the decisions as played
    ips: float  # inverse propensity: the new policy's chance over the logged one's, times the progress seen
    snips: float  # the same, self-normalised
    dr: float  # doubly robust: the model's prediction for every candidate, corrected by what was seen
    gain: float  # dr - logged
    gain_low: float  # its bootstrap lower bound, by session
    effective: float  # the held-out decisions' effective number under the new policy


class PlayOff(BaseModel):
    """Simulated learners played under the hand-set weights and under a fit's (`simulate.playoff`): skills known at
    the end, mean over the same learners under each."""

    learners: int
    sessions: int
    before: float
    hand: float
    learned: float


class Fitted(BaseModel):
    """A fit and its check, as `flashtap engine fit` writes it (`PATH`) and the server reads it."""

    id: str
    made_at: datetime
    policy: str  # the policy whose exploration the check assumed
    rows: int
    horizon: int
    strength: float
    scale: float  # progress per unit of the hand-set learning terms, on the training rows
    weights: dict[str, float]  # in the hand-set utility's units; the hand-set ones are `prior`
    prior: dict[str, float]
    check: Check | None
    playoff: PlayOff | None = (
        None  # a fit that passed its check, played against the hand-set weights on simulated learners
    )
    passed: bool
    reason: str  # in words: why it is served, or why not

    def learned(self) -> Learned | None:
        return Learned(id=self.id, weights=self.weights) if self.passed else None


# --- progress ---------------------------------------------------------------------------------------------------


def progress(events: Iterable[Event], g: Graph, params: Params | None = None) -> tuple[list[str], list[float]]:
    """The learner's attempts in order (struck ones left out) and, before each and after the last, the sum over every
    skill of its estimate: `totals[i]` is the knowledge before attempt `i`."""
    k = Knowledge(g, params or POLICY.params)
    ids: list[str] = []
    totals = [sum(k.p(s) for s in g.skills)]
    for e in ordered(events):
        if e.struck is not None:
            continue
        k.observe(e)
        ids.append(e.event_id)
        totals.append(sum(k.p(s) for s in g.skills))
    return ids, totals


def rows_of(
    events: Sequence[Event],
    decisions: Sequence[Logged],
    sessions: Mapping[str, tuple[datetime, Config | None]],
    g: Graph,
    ratings: Sequence[Rated] = (),
    told: Sequence[Told] = (),
    horizon: int = HORIZON,
    *,
    templates: Mapping[str, "RuntimeTemplate"] | None = None,
) -> list[Row]:
    """One learner's decisions as rows, oldest first: each round the engine chose that was answered and has `horizon`
    answers after it, remade (`replay.remake`) to read its candidates' features. A decision that does not remake
    exactly (every field and candidate, as `replay.replay` compares them), or whose policy is not kept, is left out:
    its features and chances would not be the ones the answer was given under (Codex on #76)."""
    hand = prior(asdict(POLICY.weights))
    ids, totals = progress(events, g)
    at = {eid: i for i, eid in enumerate(ids)}
    answered = {e.decision_id: e.event_id for e in ordered(events) if e.decision_id is not None and e.struck is None}
    out: list[Row] = []
    for d in sorted(decisions, key=lambda d: (d.at, d.session_id, d.seq)):
        eid = answered.get(d.id)
        if d.action is not Action.ROUND or d.policy not in REPLAYS or eid is None or eid not in at:
            continue
        i = at[eid]
        if i + horizon > len(ids):
            continue
        started, config = sessions.get(d.session_id, (None, None))
        if started is None or config is None:
            continue
        seen: dict[str, dict[str, float]] = {}
        c = remake(d, events, decisions, started, config, g, ratings, told, seen, templates=templates)
        if not remade_exactly(d, c):
            continue
        fitted = config.fit if config.fit is not None and kept(d.policy).version >= LEARNED_FROM else None
        learning = fitted.weights if fitted is not None else hand
        r = row(
            d.session_id,
            c.candidates,
            seen,
            c.mode,
            totals[i + horizon] - totals[i],
            learning,
            d.at,
        )
        if r is not None:
            out.append(r)
    return out


def row(
    group: str,
    candidates: Sequence[Candidate],
    seen: Mapping[str, Mapping[str, float]],
    mode: str | None,
    reward: float,
    learning: Mapping[str, float],
    at: datetime | None = None,
) -> Row | None:
    """A decision's row from its candidates and their features, `learning` being the weights its learning terms had
    (the hand-set ones, `features.prior`, or its session's fit); None when the round played is not among them."""
    open_ = [c for c in candidates if c.probability > 0 and c.mode in seen]
    picked = next((i for i, c in enumerate(open_) if c.mode == mode), None)
    if picked is None:
        return None
    return Row(
        group=group,
        xs=tuple(seen[c.mode] for c in open_),
        rests=tuple(c.utility - score(learning, seen[c.mode]) for c in open_),
        chances=tuple(c.probability for c in open_),
        picked=picked,
        reward=reward,
        at=at,
        areas=tuple(c.group or area(c.skill) for c in open_),
    )


def rows_from(
    db: "Session",
    g: Graph,
    horizon: int = HORIZON,
    *,
    templates: Mapping[str, "RuntimeTemplate"] | None = None,
) -> list[Row]:
    """Every learner's rows, oldest first across them all (`make` checks on the latest)."""
    from sqlalchemy import Engine

    from flashtap.learners import store
    from flashtap.templates.runtime import load_runtime_templates

    if templates is None:
        bind = db.get_bind()
        eng = bind if isinstance(bind, Engine) else bind.engine
        templates = load_runtime_templates(eng)
    out: list[Row] = []
    for x in store.list_learners(db):
        sessions = {s.id: (s.started_at, s.config) for s in store.sessions_of(db, x.id)}
        out += rows_of(
            store.events(db, x.id),
            store.decisions(db, x.id),
            sessions,
            g,
            store.ratings(db, x.id),
            store.told(db, x.id),
            horizon,
            templates=templates,
        )
    return sorted(out, key=lambda r: (r.at is None, r.at))


# --- the fit ----------------------------------------------------------------------------------------------------


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """a x = b by Gaussian elimination with partial pivoting; `a` is symmetric positive definite here (ridge)."""
    n = len(b)
    m = [[*row, b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        p = m[col][col]
        for r in range(col + 1, n):
            f = m[r][col] / p
            if f:
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))) / m[r][r]
    return x


@dataclass(frozen=True)
class Model:
    """Weights in the reward's units (`beta`, which predicts progress) and the scale back to the utility's."""

    beta: dict[str, float]
    scale: float

    def predict(self, x: Mapping[str, float]) -> float:
        return score(self.beta, x)

    def weights(self) -> dict[str, float]:
        """In the hand-set utility's units: what a session's `Config.fit` carries."""
        return {f: round(b / self.scale, 6) for f, b in self.beta.items()}


def _centred(r: Row) -> dict[str, float]:
    """The picked candidate's features less the decision's own mean (by the chances they were picked with), the
    learner's state (`features.STATE`) as it is. A fit then credits a round for how it differed from the others it
    could have been, not for when it came: rounds of a known skill come later, to learners who learn faster, and
    without this a fit finds consolidating "works". A constant per decision, so the choice is the same either way."""
    mean = {f: sum(p * x.get(f, 0.0) for p, x in zip(r.chances, r.xs, strict=True)) for f in FEATURES}
    x = r.xs[r.picked]
    return {f: x.get(f, 0.0) if f in STATE else x.get(f, 0.0) - mean[f] for f in FEATURES}


def _all_centred(r: Row) -> list[dict[str, float]]:
    """Every candidate of `r` centred as `_centred` does the picked one, for the model's prediction of each."""
    return [_centred(Row(r.group, r.xs, r.rests, r.chances, i, r.reward, areas=r.areas)) for i in range(len(r.xs))]


def fit(rows: Sequence[Row], hand: Mapping[str, float], strength: float = STRENGTH) -> Model | None:
    """Ridge regression of progress on the picked candidates' features, towards the hand-set weights `hand` (in the
    utility's units, `features.prior`) scaled to progress. None when the hand-set learning terms do not predict
    progress at all (a scale of 0 or less): there is then nothing sound to start from, and the hand-set weights stay."""
    if not rows:
        return None
    xs = [_centred(r) for r in rows]
    ys = [r.reward for r in rows]
    n = len(rows)
    # The scale: progress per unit of the hand-set learning terms, by least squares with an intercept.
    u = [score(hand, x) for x in xs]
    mu, my = sum(u) / n, sum(ys) / n
    var = sum((a - mu) ** 2 for a in u)
    if var <= 0:
        return None
    scale = sum((a - mu) * (y - my) for a, y in zip(u, ys, strict=True)) / var
    if scale <= 0:
        return None
    base = {f: scale * hand.get(f, 0.0) for f in FEATURES}
    base["bias"] = my - scale * mu
    # Each feature's pull towards `base`: `strength` rows' worth at its own typical size, so a rare feature (a
    # transfer check) is held as firmly as a common one. The intercept is left free.
    # The hand-set learning terms are held where they are (a pull a million times the rest): a fit to progress over a
    # few answers cannot see what a placement probe or a check is worth later, and on simulated learners one free to
    # move them weighed information below nothing and learnt less (docs/learned-policy.md). The fit adds to them.
    pull = [
        0.0
        if f == "bias"
        else (strength * HOLD if f in HAND else strength) * max(sum(x.get(f, 0.0) ** 2 for x in xs) / n, 1e-6)
        for f in FEATURES
    ]
    d = len(FEATURES)
    vec = [[x.get(f, 0.0) for f in FEATURES] for x in xs]
    a = [[sum(v[i] * v[j] for v in vec) + (pull[i] if i == j else 0.0) for j in range(d)] for i in range(d)]
    a[FEATURES.index("bias")][FEATURES.index("bias")] += 1e-9
    b = [sum(v[i] * y for v, y in zip(vec, ys, strict=True)) + pull[i] * base[f] for i, f in enumerate(FEATURES)]
    beta = _solve(a, b)
    return Model(beta=dict(zip(FEATURES, beta, strict=True)), scale=scale)


# --- the check --------------------------------------------------------------------------------------------------


def chances(row: Row, weights: Mapping[str, float], policy: Policy = POLICY) -> list[float]:
    """Each candidate's chance under the policy with `weights` for the learning terms: the rest of its utility plus
    the learning terms by `weights`, through the same softmax and uniform share as `policy.decide`."""
    us = [u + score(weights, x) for u, x in zip(row.rests, row.xs, strict=True)]
    best = max(us)
    w = [math.exp((u - best) / policy.tau) for u in us]
    total = sum(w)
    if policy.version >= BALANCE_FROM and len(row.areas) == len(us):  # each open area alike, then each kind in it
        n = len(set(row.areas))
        uniform = [1 / (n * row.areas.count(a)) for a in row.areas]
    else:
        uniform = [1 / len(us)] * len(us)
    return [(1 - policy.epsilon) * x / total + policy.epsilon * u for x, u in zip(w, uniform, strict=True)]


def check(
    rows: Sequence[Row], model: Model, hand: Mapping[str, float], policy: Policy = POLICY, seed: int = 0
) -> Check:
    """Offline estimates of the progress the fitted policy would have made on `rows`, beside what was made."""
    weights = model.weights()
    per: list[tuple[str, float, float, float, float]] = []  # group, reward, rho, rho * reward, dr term
    for r in rows:
        new = chances(r, weights, policy)
        rho = new[r.picked] / r.chances[r.picked]
        g = [model.predict(x) for x in _all_centred(r)]
        dr = sum(p * v for p, v in zip(new, g, strict=True)) + rho * (r.reward - g[r.picked])
        per.append((r.group, r.reward, rho, rho * r.reward, dr))
    n = len(per)
    if not n:
        return Check(held_out=0, logged=0, ips=0, snips=0, dr=0, gain=0, gain_low=0, effective=0)
    rhos = [p[2] for p in per]
    logged = sum(p[1] for p in per) / n
    dr = sum(p[4] for p in per) / n
    by: dict[str, list[tuple[float, float]]] = {}
    for grp, y, _, _, d in per:
        by.setdefault(grp, []).append((y, d))
    groups = sorted(by)
    rng = random.Random(seed)
    gains: list[float] = []
    for _ in range(BOOTSTRAP):
        pick = [by[groups[rng.randrange(len(groups))]] for _ in groups]
        flat = [x for g in pick for x in g]
        gains.append(sum(d - y for y, d in flat) / len(flat))
    gains.sort()
    low = gains[min(len(gains) - 1, int(LOWER * len(gains)))]
    return Check(
        held_out=n,
        logged=round(logged, 6),
        ips=round(sum(p[3] for p in per) / n, 6),
        snips=round(sum(p[3] for p in per) / sum(rhos), 6),
        dr=round(dr, 6),
        gain=round(dr - logged, 6),
        gain_low=round(low, 6),
        effective=round(sum(rhos) ** 2 / sum(x * x for x in rhos), 3),
    )


def make(
    rows: Sequence[Row],
    made_at: datetime,
    horizon: int = HORIZON,
    strength: float = STRENGTH,
    policy: Policy = POLICY,
) -> Fitted:
    """Fit on the earlier `TRAIN` share of `rows` (oldest first), check on the rest, and if the check passes, fit
    again on them all: the weights to serve. Whatever happens, the result says why."""
    hand = prior(asdict(policy.weights))
    fid = f"fit-{made_at.strftime('%Y%m%dT%H%M%S')}"

    def out(model: Model | None, c: Check | None, passed: bool, reason: str) -> Fitted:
        return Fitted(
            id=fid,
            made_at=made_at,
            policy=policy.id,
            rows=len(rows),
            horizon=horizon,
            strength=strength,
            scale=round(model.scale, 6) if model else 0.0,
            weights=model.weights() if model else hand,
            prior=hand,
            check=c,
            passed=passed,
            reason=reason,
        )

    if len(rows) < MIN_ROWS:
        return out(None, None, False, f"{len(rows)} decisions with a measured progress; a fit needs {MIN_ROWS}")
    cut = int(len(rows) * TRAIN)
    trained = fit(rows[:cut], hand, strength)
    if trained is None:
        return out(None, None, False, "the hand-set learning terms do not predict progress, so there is no sound start")
    c = check(rows[cut:], trained, hand, policy)
    if c.held_out < MIN_HELD:
        return out(trained, c, False, f"{c.held_out} decisions to check on; the check needs {MIN_HELD}")
    if c.effective < MIN_EFFECTIVE:
        return out(
            trained, c, False, f"only {c.effective:g} effective decisions to check on; it needs {MIN_EFFECTIVE:g}"
        )
    if c.gain <= 0:
        return out(
            trained,
            c,
            False,
            f"not better: progress {c.dr:g} against {c.logged:g} as played, lower bound {c.gain_low:+g}",
        )
    final = fit(rows, hand, strength) or trained
    return out(
        final,
        c,
        True,
        f"likely better on held-out decisions: progress {c.dr:g} against {c.logged:g}, lower bound {c.gain_low:+g}",
    )


# --- serving ----------------------------------------------------------------------------------------------------


def path(home: Path) -> Path:
    return home / PATH


def write(f: Fitted, home: Path) -> Path:
    p = path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(f.model_dump_json(indent=1), encoding="utf-8")
    tmp.replace(p)
    return p


def read(home: Path) -> Fitted | None:
    p = path(home)
    try:
        return Fitted.model_validate(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def serving(home: Path) -> Learned | None:
    """The weights a new session plays with: the latest fit's, if its check passed; else None (the hand-set ones)."""
    f = read(home)
    return f.learned() if f is not None else None


def describe(f: Fitted) -> list[str]:
    lines = [f"{f.id}: {f.rows} decisions, progress over {f.horizon} answers, prior strength {f.strength:g}"]
    if f.check is not None:
        c = f.check
        lines.append(
            f"  checked on {c.held_out} later decisions ({c.effective:g} effective): progress {c.logged:g} as played; "
            f"the fit's policy {c.dr:g} (doubly robust), {c.snips:g} (SNIPS), {c.ips:g} (IPS); gain {c.gain:+g}, lower bound {c.gain_low:+g}"
        )
    moved = sorted(FEATURES, key=lambda x: -abs(f.weights.get(x, 0.0) - f.prior.get(x, 0.0)))
    if f.scale:
        lines.append(
            "  moved most from the hand-set weights: "
            + ", ".join(f"{x} {f.prior.get(x, 0.0):g} -> {f.weights.get(x, 0.0):g}" for x in moved[:6] if x != "bias")
        )
    if (p := f.playoff) is not None:
        lines.append(
            f"  {p.learners} simulated learners, {p.sessions} sessions: {p.before:g} skills known before, "
            f"{p.hand:g} after with the hand-set weights, {p.learned:g} with the fit's"
        )
    lines.append(("served: " if f.passed else "not served: ") + f.reason)
    return lines
