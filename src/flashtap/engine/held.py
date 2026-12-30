"""The next round, kept (the owner, 2026-12-30): the engine's latest unanswered round is stored as it was sent, so a
page load has it without asking the engine, and refreshing shows the same round instead of drawing another. It is
replaced once an answer to it is logged. A round loaded `LOADS` times over without one is taken to be broken: the next
load leaves it, and its kind, out of the new session.

The browser stores the one after by asking for it as soon as an answer lands (`sessions.next_decision` keeps every
round it makes). When that answers "session over" the next session's first round is made then (`server/app.py`), so
tomorrow's first load has it too."""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from flashtap import rounds
from flashtap.engine.policy import Action, Config
from flashtap.learners import store
from flashtap.learners.models import Attempt, HeldRound, Sitting, utc

if TYPE_CHECKING:
    from flashtap.engine.sessions import Next, SessionInfo

LOADS = 5  # refreshes that show the same round; the one after replaces it

_PLAYABLE = (Action.ROUND, Action.CHOICE)


def keep(db: Session, learner_id: str, out: "Next") -> None:
    """Hold `out`, a decision just made, in the caller's transaction. A break or the end leaves nothing to hold."""
    row = db.get(HeldRound, learner_id)
    if out.action not in _PLAYABLE:
        if row is not None:
            db.delete(row)
        return
    payload = out.model_dump(mode="json")
    if row is None:
        db.add(HeldRound(learner_id=learner_id, session_id=out.session_id, seq=out.seq, loads=0, payload=payload))
    else:
        row.session_id, row.seq, row.loads, row.payload = out.session_id, out.seq, 0, payload


def picked(db: Session, learner_id: str, out: "Next") -> None:
    """A held choice now has its pick: hold the picked round."""
    row = db.get(HeldRound, learner_id)
    if row is not None and (row.session_id, row.seq) == (out.session_id, out.seq):
        row.payload = out.model_dump(mode="json")
        db.commit()


def _answered(db: Session, row: HeldRound) -> bool:
    return db.scalar(select(Attempt.event_id).where(Attempt.decision_id == row.payload["id"]).limit(1)) is not None


def waiting(db: Session, learner_id: str) -> bool:
    row = db.get(HeldRound, learner_id)
    return row is not None and not _answered(db, row)


def resume(db: Session, learner_id: str, at: datetime | None = None) -> "tuple[SessionInfo | None, list[str]]":
    """The held round's session, to play on from, counting this load; or None with the kinds to leave out of the new
    session (a round that has been loaded too often)."""
    from flashtap.engine.sessions import Next, Resume, SessionInfo

    store.get_learner(db, learner_id)
    store.hold(db, learner_id)
    row = db.get(HeldRound, learner_id)
    if row is None or _answered(db, row):
        db.rollback()
        return None, []
    try:
        out = Next.model_validate(row.payload)
    except ValueError:  # stored by a version of the app whose rounds had another shape
        out = None
    sitting = db.get(Sitting, row.session_id)
    modes = [] if out is None else _modes(out)
    retired = any(m in {x.value for x in rounds.DISABLED} for m in modes)
    if out is None or sitting is None or sitting.config is None or retired or row.loads >= LOADS:
        broken = modes if row.loads >= LOADS else []
        db.delete(row)
        db.commit()
        return None, broken
    row.loads += 1
    config = Config.model_validate(sitting.config)
    started = utc(sitting.started_at)
    over = config.max_minutes > 0 and (at or store.now()) - started >= timedelta(minutes=config.max_minutes)
    info = SessionInfo(
        id=sitting.id,
        learner_id=learner_id,
        policy=sitting.policy or out.policy,
        config=config,
        started_at=started,
        resume=Resume(seq=row.seq, next=out, last=over),
    )
    db.commit()
    return info, []


def _modes(out: "Next") -> list[str]:
    """The kinds a held decision shows: its round's (or the picked offer's), else both offers'."""
    if out.offers is not None:
        return [o.mode for i, o in enumerate(out.offers) if out.picked in (None, i)]
    if out.round is not None:
        return [out.round.mode.value]
    if out.template_round is not None:
        return [out.template_round.candidate_key or out.template_round.template_id]
    return []
