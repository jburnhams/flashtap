"""A correction to the chance of a right first answer, from how the learner has been doing lately. Logged, not used.

The engine's `p_right` (`model.Knowledge`: the skills a round needs, and the chance of a lucky tap) says little more than
the learner's average does, and rates skills not yet seen far too low. This is a small logistic regression over that
number and recent form: the share right of the learner's last answers on the kind of round and on any kind, and whether
the kind is new to them. It is fitted with the engine's weights (the `engine_fit` job), held near "no correction", and
kept only while it predicts the latest answers better than the engine alone and than the correction already kept.

Nothing is chosen by it: `shared.py` writes `p_corrected` beside `p_right` for each candidate of a decision, so the two
can be compared on answers still to come before the scheduler takes it up.
"""

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from flashtap.engine.learned import _solve  # pyright: ignore[reportPrivateUsage]
from flashtap.engine.model import Knowledge, Params, graph
from flashtap.learners.evidence import Event, ordered

PATH = "p-right-correction.json"  # beside the settings
KIND_LAST = 6  # answers on the kind that are recent form
ALL_LAST = 20  # and on any kind
SHRINK = 4.0  # answers' worth of the usual share a short run is padded with
MIN_ROWS = 200
HOLD_OUT = 0.3
LAMBDA = 1.0  # pull toward no correction, in answers' worth
STEPS = 25
NONE = (0.0, 1.0, 0.0, 0.0, 0.0)  # the engine's own number, unchanged


def _logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def features(p_right: float, kind: Sequence[bool], every: Sequence[bool], base: float) -> tuple[float, ...]:
    """`kind` and `every` are the learner's earlier first answers, oldest first: on this kind of round, and on any."""
    k, a = kind[-KIND_LAST:], every[-ALL_LAST:]
    return (
        1.0,
        _logit(p_right),
        _logit((sum(k) + SHRINK * base) / (len(k) + SHRINK)),
        _logit((sum(a) + SHRINK * base) / (len(a) + SHRINK)),
        0.0 if k else 1.0,
    )


def _apply(weights: Sequence[float], x: Sequence[float]) -> float:
    z = sum(w * v for w, v in zip(weights, x, strict=True))
    return 1 / (1 + math.exp(-min(max(z, -30.0), 30.0)))


class Correction(BaseModel):
    id: str
    base: float  # the usual share right, which short runs are padded with
    weights: list[float]
    rows: int
    loss: float  # log loss on the latest answers, held out of the fit
    engine_loss: float  # the engine's own on the same answers

    def predict(self, p_right: float, kind: Sequence[bool], every: Sequence[bool]) -> float:
        return _apply(self.weights, features(p_right, kind, every, self.base))


@dataclass(frozen=True)
class Answer:
    at: datetime
    p_right: float  # as the engine saw it before this answer
    kind: tuple[bool, ...]
    every: tuple[bool, ...]
    right: bool


def answers(log: Sequence[Event]) -> list[Answer]:
    """One learner's answered rounds, each with what was known just before it. Struck and trial rounds are left out."""
    k = Knowledge(graph(skills={s.skill for e in log for s in e.skills}), Params())
    kinds: dict[str, list[bool]] = {}
    every: list[bool] = []
    out: list[Answer] = []
    for e in ordered(log):
        if e.struck is None and not e.trial:
            seen = kinds.setdefault(e.mode, [])
            p = k.p_right([s.skill for s in e.skills], e.options)
            out.append(Answer(e.presented_at, p, tuple(seen[-KIND_LAST:]), tuple(every[-ALL_LAST:]), e.first_correct))
            seen.append(e.first_correct)
            every.append(e.first_correct)
        k.observe(e)
    return out


def _loss(pairs: Sequence[tuple[float, bool]]) -> float:
    return -sum(math.log(max(p if y else 1 - p, 1e-6)) for p, y in pairs) / len(pairs)


def _train(xs: Sequence[tuple[float, ...]], ys: Sequence[bool]) -> list[float]:
    """Ridge logistic regression by Newton's method, pulled toward `NONE`."""
    w = list(NONE)
    n = len(w)
    for _ in range(STEPS):
        grad = [LAMBDA * (w[i] - NONE[i]) for i in range(n)]
        hess = [[LAMBDA if i == j else 0.0 for j in range(n)] for i in range(n)]
        for x, y in zip(xs, ys, strict=True):
            p = _apply(w, x)
            for i in range(n):
                grad[i] += (p - y) * x[i]
                for j in range(n):
                    hess[i][j] += p * (1 - p) * x[i] * x[j]
        w = [a - d for a, d in zip(w, _solve(hess, grad), strict=True)]
    return w


def make(rows: Sequence[Answer], at: datetime, kept: Correction | None = None) -> tuple[Correction | None, str]:
    """Fit on the earlier answers and judge on the latest: the new correction, or None and why the kept one stays."""
    if len(rows) < MIN_ROWS:
        return None, f"{len(rows)} answers, {MIN_ROWS} needed"
    rows = sorted(rows, key=lambda r: r.at)
    cut = int(len(rows) * (1 - HOLD_OUT))
    train, test = rows[:cut], rows[cut:]
    base = sum(r.right for r in train) / len(train)
    w = _train([features(r.p_right, r.kind, r.every, base) for r in train], [r.right for r in train])
    loss = _loss([(_apply(w, features(r.p_right, r.kind, r.every, base)), r.right) for r in test])
    engine = _loss([(r.p_right, r.right) for r in test])
    if loss >= engine:
        return None, f"no better than the engine ({loss:.4f} against {engine:.4f})"
    if kept is not None and loss >= _loss([(kept.predict(r.p_right, r.kind, r.every), r.right) for r in test]):
        return None, f"no better than {kept.id}"
    fitted = Correction(
        id=f"correction-{at:%Y%m%dT%H%M%S}",
        base=base,
        weights=w,
        rows=len(rows),
        loss=round(loss, 6),
        engine_loss=round(engine, 6),
    )
    return fitted, f"better than the engine ({loss:.4f} against {engine:.4f})"


def write(c: Correction, home: Path) -> Path:
    p = home / PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(c.model_dump_json(indent=1), encoding="utf-8")
    tmp.replace(p)
    return p


def read(home: Path) -> Correction | None:
    try:
        c = Correction.model_validate(json.loads((home / PATH).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None
    return c if len(c.weights) == len(NONE) else None


def refit(logs: Mapping[str, Sequence[Event]], home: Path, at: datetime) -> str:
    """Fit from every learner's log, keep it if it earns its place, and say what happened."""
    fitted, why = make([a for log in logs.values() for a in answers(log)], at, read(home))
    if fitted is None:
        return f"kept as before: {why}"
    write(fitted, home)
    return f"{fitted.id}: {why}"
