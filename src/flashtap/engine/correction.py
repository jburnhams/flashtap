"""A correction to the chance of a right first answer, from how the learner has been doing lately.

The engine's `p_right` (`model.Knowledge`: the skills a round needs, and the chance of a lucky tap) says little more than
the learner's average does, and rates skills not yet seen far too low. This is a small logistic regression over that
number and recent form: the share right of the learner's last answers on the kind of round and on any kind, and whether
the kind is new to them. It is fitted with the engine's weights (the `engine_fit` job), held near "no correction", and
kept only while it predicts the latest answers better than the engine alone and than the correction already kept.

The picker starts its guess of a made round from it (`picker.py`), and logs that guess on the decision. The engine's own
choice reads only its own chance.
"""

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from flashtap.engine.learned import _solve  # pyright: ignore[reportPrivateUsage]
from flashtap.learners.models import Attempt, Decision, Tombstone, utc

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
    at: datetime  # when it was fitted: it says nothing about decisions made before
    base: float = Field(gt=0, lt=1, allow_inf_nan=False)  # the usual share right, which short runs are padded with
    weights: list[Annotated[float, Field(allow_inf_nan=False)]]
    rows: int
    loss: float  # log loss on the latest answers, held out of the fit
    engine_loss: float  # the engine's own on the same answers

    def predict(self, p_right: float, kind: Sequence[bool], every: Sequence[bool]) -> float:
        return _apply(self.weights, features(p_right, kind, every, self.base))


@dataclass(frozen=True)
class Answer:
    at: datetime  # when the round was decided
    p_right: float  # what the engine recorded for the round it chose
    kind: tuple[bool, ...]
    every: tuple[bool, ...]
    right: bool


def known(at: datetime, kind: str | None = None) -> tuple[ColumnElement[bool], ...]:
    """The attempts that could be seen at `at`: received by then, not yet struck out, and no trials. The query joins
    `Tombstone` outward."""
    seen = (
        Attempt.received_at < at,
        or_(Tombstone.event_id.is_(None), Tombstone.at > at),
        Attempt.trial.is_not(True),
    )
    return seen if kind is None else (*seen, Attempt.mode == kind)


def form(db: Session, learner_id: str, at: datetime) -> tuple[dict[str, list[bool]], list[bool]]:
    """The learner's last answers as they stood at `at`, oldest first: on each kind, and on any."""
    base = (
        select(
            Attempt.mode,
            Attempt.first_correct,
            func.row_number()
            .over(partition_by=Attempt.mode, order_by=(Attempt.presented_at.desc(), Attempt.event_id.desc()))
            .label("of_kind"),
            func.row_number().over(order_by=(Attempt.presented_at.desc(), Attempt.event_id.desc())).label("of_all"),
        )
        .outerjoin(Tombstone, Tombstone.event_id == Attempt.event_id)
        .where(Attempt.learner_id == learner_id, *known(at))
        .subquery()
    )
    rows = db.execute(
        select(base).where(or_(base.c.of_kind <= KIND_LAST, base.c.of_all <= ALL_LAST)).order_by(base.c.of_all.desc())
    ).all()
    kinds: dict[str, list[bool]] = {}
    for r in rows:
        if r.of_kind <= KIND_LAST:
            kinds.setdefault(r.mode, []).append(r.first_correct)
    return kinds, [r.first_correct for r in rows if r.of_all <= ALL_LAST]


def answers(db: Session) -> list[Answer]:
    """Every answered round the engine chose, with its recorded chance and the form known when it chose. Struck and
    trial rounds are left out."""
    q = (
        select(Decision, Attempt.mode, Attempt.first_correct)
        .join(Attempt, Attempt.decision_id == Decision.id)
        .outerjoin(Tombstone, Tombstone.event_id == Attempt.event_id)
        # The engine's own choices only: a round the picker played (`picker.py`) may be at another step than the
        # candidate the engine weighed for its kind, so that candidate's chance is not a forecast of its answer.
        .where(Tombstone.event_id.is_(None), Attempt.trial.is_not(True), Decision.policy.like("utility@%"))
        .order_by(Decision.at, Decision.id)
    )
    out: list[Answer] = []
    for d, mode, right in db.execute(q).all():
        p = next((c.get("p_right") for c in d.candidates if c.get("mode") == mode), None)
        if p is None:
            continue
        kinds, every = form(db, d.learner_id, utc(d.at))
        out.append(Answer(utc(d.at), float(p), tuple(kinds.get(mode, [])), tuple(every), right))
    return out


def _loss(pairs: Sequence[tuple[float, bool]]) -> float:
    return -sum(math.log(max(p if y else 1 - p, 1e-6)) for p, y in pairs) / len(pairs)


def _objective(w: Sequence[float], xs: Sequence[tuple[float, ...]], ys: Sequence[bool]) -> float:
    pull = sum((a - b) ** 2 for a, b in zip(w, NONE, strict=True)) * LAMBDA / 2
    return pull - sum(
        math.log(max(_apply(w, x) if y else 1 - _apply(w, x), 1e-12)) for x, y in zip(xs, ys, strict=True)
    )


def _train(xs: Sequence[tuple[float, ...]], ys: Sequence[bool]) -> list[float]:
    """Ridge logistic regression by Newton's method, pulled toward `NONE`; a step is halved until it helps."""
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
        step = _solve(hess, grad)
        now = _objective(w, xs, ys)
        for halves in range(30):
            tried = [a - d / 2**halves for a, d in zip(w, step, strict=True)]
            if _objective(tried, xs, ys) < now:
                w = tried
                break
        else:
            break
    return w


def make(rows: Sequence[Answer], at: datetime, kept: Correction | None = None) -> tuple[Correction | None, str, bool]:
    """Fit on the earlier answers and judge on the latest. Returns the new correction or None, why, and whether the
    kept one has stopped beating the engine and must go."""
    if len(rows) < MIN_ROWS:
        return None, f"{len(rows)} answers, {MIN_ROWS} needed", False
    rows = sorted(rows, key=lambda r: r.at)
    cut = int(len(rows) * (1 - HOLD_OUT))
    train, test = rows[:cut], rows[cut:]
    base = (sum(r.right for r in train) + 1) / (len(train) + 2)
    w = _train([features(r.p_right, r.kind, r.every, base) for r in train], [r.right for r in train])
    loss = _loss([(_apply(w, features(r.p_right, r.kind, r.every, base)), r.right) for r in test])
    engine = _loss([(r.p_right, r.right) for r in test])
    old = None if kept is None else _loss([(kept.predict(r.p_right, r.kind, r.every), r.right) for r in test])
    stale = old is not None and old >= engine
    if loss >= engine:
        return None, f"no better than the engine ({loss:.4f} against {engine:.4f})", stale
    if kept is not None and old is not None and not stale and loss >= old:
        return None, f"no better than {kept.id}", False
    fitted = Correction(
        id=f"correction-{at:%Y%m%dT%H%M%S}",
        at=at,
        base=base,
        weights=w,
        rows=len(rows),
        loss=round(loss, 6),
        engine_loss=round(engine, 6),
    )
    return fitted, f"better than the engine ({loss:.4f} against {engine:.4f})", stale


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


Form = tuple[Correction, dict[str, list[bool]], list[bool]]
"""The kept correction, and the learner's earlier first answers on each kind and on any."""


def form_at(db: Session, learner_id: str, at: datetime, home: Path) -> Form | None:
    """The learner's form as it was at `at`. None with no correction, or one fitted since, which could have learned from
    the answer it would be guessing."""
    c = read(home)
    if c is None or c.at > at:
        return None
    return (c, *form(db, learner_id, at))


def refit(db: Session, home: Path, at: datetime) -> str:
    """Fit from the decisions made and their answers, keep it if it earns its place, and say what happened."""
    fitted, why, stale = make(answers(db), at, read(home))
    if fitted is not None:
        write(fitted, home)
        return f"{fitted.id}: {why}"
    if stale:
        (home / PATH).unlink(missing_ok=True)
        return f"dropped the kept correction, which the engine now beats: {why}"
    return f"kept as before: {why}"
