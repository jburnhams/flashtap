"""Some of the rounds made overnight are reviewed before a learner sees them (learning-research
`design/flashtap-way-forward.md`, phase 2, night job step 8: "An agent review of some").

The reviewer is strata-agent's round review (its `docs/round-review.md`), the one that reviews drafts: it sees the
board as drawn, tries each round before it is shown the key, and puts rounds to a second model blind. The owner,
2026-12-31: use it, and do not build a second, worse reader here. So this module holds only what is Flashtap's own:

- **Which rounds** (`choose`): every made round of a template nobody has answered yet, and one in ten of the rest,
  drawn at random when the set is made. The plan's wording is "a template on watch"; that mark is not built yet, and
  its smaller points settle on "never played". A carried round keeps the review it had. Only a round of a stored
  template is drawn, since that is what a review kit of exact rounds can be made for.
- **What is asked** (`due`): the rounds waiting, by template and version, as the step and seed that rebuild
  each one. The same round made for two learners is one round here, and nothing of a learner is in it. strata-agent
  reads this (`flashtap rounds due --json`), makes a kit of exactly those rounds
  (`flashtap kinds kit --template ... --rounds ...`) and reviews it.
- **What comes back** (`record`, `flashtap rounds reviewed FILE`): the review's findings, each on a round of the kit
  or on the whole kind. A round with a blocker, a major or a wrong-answer finding is withdrawn, as is every waiting
  round of a template with such a finding on the kind; `held` then keeps that template out of the next night's set
  (`made.make`), one night only. Anything less is kept on the round to be read and holds nothing back.

Until a review comes back the rounds stay `due` and stay in play: a night with no reviewer is not a failed night.
"""

import math
import random
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from flashtap.engine import made
from flashtap.learners.models import Attempt, MadeRound, MadeSet

DUE, CLEAN, MINOR, MAJOR = "due", "clean", "minor", "major"
ONE_IN = 10  # of the rounds of templates already played
HOLD = timedelta(hours=36)  # covers the next night (24 h on) and not the one after
MAX_FINDINGS = 12  # kept per round
WITHDRAWS = frozenset({"blocker", "major"})  # the round review's severities that no learner should meet
WRONG_ANSWER = "wrong_answer"  # its category for a doubt about the keyed answer: never minor, whatever it was called


def choose(db: Session, set_id: str, played: set[str] | None = None) -> int:
    """Mark the rounds of a set that are to be reviewed, and say how many. Only rounds with no review yet are drawn,
    so a carried round is not reviewed twice. Called once for a set, when it is made (`made.make`): a second call
    would draw a tenth of what the first left."""
    rows = [r for r in made.rounds_of(db, set_id, made.UNPLAYED) if r.review is None and r.template_id is not None]
    if not rows:
        return 0
    if played is None:  # kinds anyone has answered; given only by a caller that already knows
        modes = {r.mode for r in rows}
        played = set(db.scalars(select(Attempt.mode).where(Attempt.mode.in_(modes)).distinct()))
    fresh = [r for r in rows if r.mode not in played]
    rest = [r for r in rows if r.mode in played]
    rng = random.Random(f"review:{set_id}")  # noqa: S311 - a draw of rounds to review, nothing secret
    drawn = rng.sample(rest, math.ceil(len(rest) / ONE_IN)) if rest else []
    for r in (*fresh, *drawn):
        r.review = DUE
    db.flush()
    return len(fresh) + len(drawn)


class RoundRef(BaseModel, frozen=True):
    """What rebuilds one made round of a template version: its step and seed (a step sets its own tiles)."""

    level: int
    seed: int

    @property
    def tail(self) -> str:
        """How a kit's id for this round ends (`reviewkit.make_template`)."""
        return f"-L{self.level}-s{self.seed}"


class Wanted(BaseModel):
    """The rounds of one template version waiting for a review. `rounds_arg` is them as `flashtap kinds kit --rounds`
    takes them, so the reviewer's side builds no string of its own."""

    template_id: str
    version: int
    rounds: list[RoundRef]
    rounds_arg: str


def _waiting(db: Session) -> list[MadeRound]:
    return list(
        db.scalars(
            select(MadeRound)
            .join(MadeSet, MadeSet.id == MadeRound.set_id)
            .where(
                MadeRound.review == DUE,
                MadeRound.state == made.UNPLAYED,
                MadeSet.status == made.GOOD,
                MadeRound.template_id.is_not(None),
                MadeRound.level.is_not(None),
            )
            .order_by(MadeRound.template_id, MadeRound.version, MadeRound.level, MadeRound.seed, MadeRound.id)
        )
    )


def _ref(r: MadeRound) -> RoundRef:
    return RoundRef(level=r.level or 0, seed=r.seed)


def due(db: Session) -> list[Wanted]:
    """Every round waiting for a review in the sets in play, by template and version. A round played before its turn
    is no longer asked for: `due` left on a played round is what the weekly report counts as shown unreviewed."""
    by: defaultdict[tuple[str, int], list[RoundRef]] = defaultdict(list)
    for r in _waiting(db):
        if r.template_id is not None and _ref(r) not in by[(r.template_id, r.version)]:
            by[(r.template_id, r.version)].append(_ref(r))
    return [
        Wanted(
            template_id=t,
            version=v,
            rounds=rs,
            rounds_arg=",".join(f"{r.level}:{r.seed}" for r in rs),
        )
        for (t, v), rs in sorted(by.items())
    ]


class Finding(BaseModel):
    """One finding of the round review, as it writes them: `round` is a round id of the kit, or "kind"."""

    round: str = "kind"
    severity: str = "minor"  # blocker, major, minor or nit
    category: str = "other"
    title: str = ""
    body: str = ""
    evidence: str = ""

    @property
    def withdraws(self) -> bool:
        return self.severity in WITHDRAWS or self.category == WRONG_ANSWER


class Review(BaseModel):
    """One finished review of a kit of made rounds. `rounds` are the ones the kit held: a round not named was not
    reviewed and stays due, so a kit cut short credits nothing it did not show."""

    template_id: str
    version: int
    rounds: list[RoundRef]
    findings: list[Finding] = Field(default_factory=list[Finding])
    run_id: int | str | None = None  # strata-agent's run, where the whole review can be read
    model: str = ""
    solver_disagreed: list[str] = Field(default_factory=list[str])  # kit round ids the blind solver did not agree on


class RecordedOut(BaseModel):
    clean: int
    minor: int
    major: int
    unknown: int
    dropped: dict[str, list[str]]


@dataclass
class Recorded:
    """What taking in some reviews came to."""

    clean: int = 0
    minor: int = 0
    major: int = 0
    unknown: int = 0  # rounds a review named that are not waiting: played, carried away or already reviewed
    dropped: dict[str, list[str]] = field(default_factory=dict[str, list[str]])  # template -> why rounds were withdrawn

    def counts(self) -> dict[str, int]:
        return {"clean": self.clean, "minor": self.minor, "major": self.major, "unknown": self.unknown}


def record(db: Session, now: datetime, reviews: Sequence[Review]) -> Recorded:
    """Keep each review on the rounds it covered, for every learner the round was made for, and withdraw what no
    learner should meet."""
    out = Recorded()
    waiting: defaultdict[tuple[str, int, RoundRef], list[MadeRound]] = defaultdict(list)
    for r in _waiting(db):
        waiting[(r.template_id or "", r.version, _ref(r))].append(r)
    for rv in reviews:
        on_kind = [f for f in rv.findings if f.round == "kind"]
        for ref in rv.rounds:
            rows = waiting.pop((rv.template_id, rv.version, ref), [])
            if not rows:
                out.unknown += 1
                continue
            mine = [f for f in rv.findings if f.round != "kind" and f.round.endswith(ref.tail)]
            found = [*mine, *on_kind][:MAX_FINDINGS]
            # A nit is polish no learner is harmed by: kept to be read, and the round is still clean (`templates/reviews.py`).
            polish = all(f.severity == "nit" for f in found)
            result = MAJOR if any(f.withdraws for f in found) else CLEAN if polish else MINOR
            notes: dict[str, Any] = {
                "run_id": rv.run_id,
                "model": rv.model,
                "findings": [f.model_dump() for f in found],
                "solver_disagreed": any(x.endswith(ref.tail) for x in rv.solver_disagreed),
            }
            for row in rows:
                row.review, row.reviewed_at, row.review_notes = result, now, notes
                if result == MAJOR:
                    row.state = made.WITHDRAWN
            if result == MAJOR:
                out.dropped.setdefault(rv.template_id, []).extend(f.title or f.body for f in found if f.withdraws)
            setattr(out, result, getattr(out, result) + len(rows))
    db.commit()
    return out


def held(db: Session, now: datetime) -> set[str]:
    """Templates a review found a major fault in since the night before: not made tonight."""
    rows = db.execute(
        select(MadeRound.template_id, MadeRound.mode).where(
            MadeRound.review == MAJOR, MadeRound.reviewed_at >= now - HOLD
        )
    )
    return {t or m for t, m in rows}
