"""The next round, kept (the owner, 2026-12-30): the engine's latest unanswered round is stored as it was sent, so a
page load has it without asking the engine, and refreshing shows the same round instead of drawing another. It is
replaced once an answer to it is logged. A round loaded `LOADS` times over without one is taken to be broken: the next
load leaves it, and its kind, out of the new session.

A held round is replaced only once the server has an answer to it: a browser whose answer is slow to arrive asks
for the next decision anyway, and `settle` moves the hold on when the answer lands. The browser stores the one after
by asking for it as soon as an answer lands (`sessions.next_decision`). When that answers "session over" the next
session's first round is made then (`server/app.py`), so tomorrow's first load has it too."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from flashtap import rounds
from flashtap.engine.policy import Action, Config
from flashtap.learners import store
from flashtap.learners.models import Attempt, Decision, HeldRound, MadeRound, Sitting, utc

if TYPE_CHECKING:
    from flashtap.engine.sessions import Next, SessionInfo

LOADS = 5  # refreshes that show the same round; the one after replaces it

UNSHOWN = -1  # `loads` of a round made ahead: no page has had it, and its session's time has not started
_PLAYABLE = (Action.ROUND, Action.CHOICE)


def keep(db: Session, learner_id: str, out: "Next") -> None:
    """Hold `out`, a decision just made, in the caller's transaction. A break or the end leaves nothing to hold."""
    row = db.get(HeldRound, learner_id)
    if row is not None and (row.session_id, row.seq + 1) == (out.session_id, out.seq) and not _answered(db, row):
        # The browser moved on before its answer arrived: `settle` moves the hold when it does. Two decisions on with
        # still no answer, none is coming.
        return
    if out.action not in _PLAYABLE:
        if row is not None and row.session_id == out.session_id:  # never a newer session's hold
            db.delete(row)
        return
    _put(db, row, learner_id, out, 0)


def ahead(db: Session, learner_id: str) -> None:
    """The round just held was made ahead: no page has been sent it yet."""
    row = db.get(HeldRound, learner_id)
    if row is not None:
        row.loads = UNSHOWN
        db.commit()


def _put(db: Session, row: HeldRound | None, learner_id: str, out: "Next", loads: int) -> None:
    payload = out.model_dump(mode="json")
    if row is None:
        db.add(HeldRound(learner_id=learner_id, session_id=out.session_id, seq=out.seq, loads=loads, payload=payload))
    else:
        row.session_id, row.seq, row.loads, row.payload = out.session_id, out.seq, loads, payload


def picked(db: Session, learner_id: str, session_id: str, seq: int, offer: int) -> None:
    """A held choice has its pick: hold the picked round, in the pick's own transaction."""
    row = db.get(HeldRound, learner_id)
    if row is None or (row.session_id, row.seq) != (session_id, seq):
        return
    chosen = row.payload["offers"][offer]
    took = {k: chosen[k] for k in ("round", "template_round", "skill", "skill_title")}
    row.payload = {**row.payload, **took, "picked": offer}


def settle(db: Session, learner_id: str, build: "Callable[[str, int], Next]") -> bool:
    """An answer has landed. If the session had already moved on past the held round, hold where it got to (`build`
    makes that decision again); True if it got to its end, so the next session's first round is to be made."""
    store.hold(db, learner_id)
    row = db.get(HeldRound, learner_id)
    if row is None or not _answered(db, row):
        db.rollback()
        return False
    latest = db.scalar(
        select(Decision).where(Decision.session_id == row.session_id).order_by(Decision.seq.desc()).limit(1)
    )
    if latest is None or latest.seq <= row.seq:
        db.rollback()
        return False
    ended = latest.action == Action.END.value
    if latest.action in {a.value for a in _PLAYABLE}:
        _put(db, row, learner_id, build(row.session_id, latest.seq), 0)
    else:
        db.delete(row)
    db.commit()
    return ended


def _answered(db: Session, row: HeldRound) -> bool:
    return db.scalar(select(Attempt.event_id).where(Attempt.decision_id == row.payload["id"]).limit(1)) is not None


def waiting(db: Session, learner_id: str) -> bool:
    row = db.get(HeldRound, learner_id)
    return row is not None and not _answered(db, row)


def resume(
    db: Session, learner_id: str, playable: "Callable[[str, Config], bool]", at: datetime | None = None
) -> "tuple[SessionInfo | None, list[str]]":
    """The held round's session, to play on from, counting this load; or None with the kinds to leave out of the new
    session (a round that has been loaded too often). `playable` says whether decision `id` can still be played and
    judged: not after its template is withdrawn, or an update that no longer makes its round."""
    from flashtap.engine.sessions import Next, Resume, SessionInfo

    store.get_learner(db, learner_id)
    row = db.get(HeldRound, learner_id)
    if row is None or _answered(db, row):
        db.rollback()
        return None, []
    seen = dict(row.payload)
    try:
        out = Next.model_validate(row.payload)
    except ValueError:  # stored by a version of the app whose rounds had another shape
        out = None
    sitting = db.get(Sitting, row.session_id)
    config = Config.model_validate(sitting.config) if sitting is not None and sitting.config else None
    modes = [] if out is None else _modes(out)
    retired = any(m in {x.value for x in rounds.DISABLED} for m in modes)
    # Sessions planned before 0.166.0 offered a choice of two, which Play no longer draws: a new one starts instead.
    chooses = config is not None and config.choice_every > 0
    ok = out is not None and config is not None and not retired and not chooses and playable(out.id, config)
    store.hold(db, learner_id)  # after the check, which reads on connections of its own
    row = db.get(HeldRound, learner_id, populate_existing=True)  # as it is now, not as read before the check
    if row is None or _answered(db, row):
        db.rollback()
        return None, []
    if row.payload != seen:  # it moved on while being checked: check what is held now
        db.rollback()
        return resume(db, learner_id, playable, at)
    when = at or store.now()
    cold = ok and out is not None and row.loads == UNSHOWN and _opens_cold(db, learner_id, out, when)
    if chooses and out is not None and row.loads == UNSHOWN and out.policy.startswith("picker@"):
        _put_back(db, out)  # made ahead and never shown: still to play in the session that starts instead
    if not ok or out is None or config is None or row.loads >= LOADS or cold:
        broken = modes if row.loads >= LOADS else []
        db.delete(row)
        db.commit()
        return None, broken
    sitting = db.get_one(Sitting, row.session_id)
    if row.loads == UNSHOWN:
        sitting.started_at = when  # its time starts when the learner first has it, not when it was made
    row.loads += 1
    started = utc(sitting.started_at)
    over = config.max_minutes > 0 and when - started >= timedelta(minutes=config.max_minutes)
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


def _opens_cold(db: Session, learner_id: str, out: "Next", when: datetime) -> bool:
    """Whether a round made ahead by the picker turns out to open a session after time away without being a gentle
    one. It was chosen as the sitting before ended, when the learner had not been away; now they have, so it is
    put back in their set and the caller starts afresh, where the picker's first choice is gentle (`engine/picker.py`:
    by time away, so the gentle question comes once or twice a day and not at every sitting)."""
    from flashtap.engine import picker
    from flashtap.engine.policy import Why

    if not out.policy.startswith("picker@") or Why.GENTLE in out.rationale:
        return False
    last = db.scalar(select(func.max(Attempt.answered_at)).where(Attempt.learner_id == learner_id))
    if last is None or when - utc(last) < picker.GAP:
        return False
    _put_back(db, out)
    return True


def _put_back(db: Session, out: "Next") -> None:
    """Undo the picker's choice of a round the learner never had: the round as it was, and the decision unseen."""
    from flashtap.engine import made

    decision = db.get_one(Decision, out.id)
    log = decision.picker or {}
    row = db.get(MadeRound, str(log.get("made", "")))
    if row is not None and row.state == made.PLAYED:
        # It was never shown: the round is as it was before the choice, still to play or last shown when it was, so
        # a round due back is still due and a set going round keeps its order.
        before = log.get("before")
        if before is not None:
            row.played_at = datetime.fromisoformat(str(before))
        elif not (log.get("again") or log.get("back")):
            # A log from before 0.133.0 has no `before`: a round it says had been shown stays played.
            row.state, row.played_at = made.UNPLAYED, None
    decision.picker = {**log, "unseen": True}  # and the decision showed nothing (`picker.shown`)


def _modes(out: "Next") -> list[str]:
    """The kinds a held decision shows: its round's (or the picked offer's), else both offers'."""
    if out.offers is not None:
        return [o.mode for i, o in enumerate(out.offers) if out.picked in (None, i)]
    if out.round is not None:
        return [out.round.mode.value]
    if out.template_round is not None:
        return [out.template_round.candidate_key or out.template_round.template_id]
    return []
