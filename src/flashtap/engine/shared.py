"""Each engine decision, and what became of it, written to the shared recommender's log too (`strata_python.recommend`).

Flashtap keeps its own decision log (`decisions`: the engine's candidates with all their terms, choices of two, the learner's pick,
and a replay across every policy version) and that stays what a replay reads. This is a second copy in the shared log's shape, so the
tools built on that log (offline comparison of policies, the chance of every candidate, pruning and forgetting a person) work on
Flashtap's data as they do on another app's, and so a change to the shared engine can be checked against what Flashtap did.

What is written: a round (or a choice of two) of an engine session made by the shared engine's draw (utility@53 on), as one decision whose
id is `<session>:<seq>`, with every candidate (its utility as its own score, its area as its group, its chance) and an `answered` event
when the round is answered (the attempt's id as the key, 1 for a right first answer, 0 for a wrong one), a `picked` event when the learner picks from a choice of two, and a `struck` event when a grown-up strikes an answer out (the log is append-only: whatever reads it leaves out answers that were struck). A decision whose copy failed is made again the next time it is asked for or answered. Breaks and ends choose nothing
and are not written. A failure here is logged and never reaches the learner: the shared copy is a copy.
"""

import logging
from contextlib import suppress
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from strata_python import recommend
from strata_python.recommend.store import DecisionLog

from flashtap import settings
from flashtap.engine import correction
from flashtap.engine.policy import _AREA_OF, ENGINE_FROM, Action, Choice, kept  # pyright: ignore[reportPrivateUsage]
from flashtap.learners.models import RECOMMEND, Decision, utc
from flashtap.learners.store import logged
from flashtap.mechanics import Mode

LOG = logging.getLogger(__name__)
SURFACE = "flashtap:next"
_MODE_VALUES = frozenset(m.value for m in Mode)


Form = tuple[correction.Correction, dict[str, list[bool]], list[bool]]
"""The kept correction, and the learner's earlier first answers on each kind and on any (`correction.py`)."""


def _corrected(form: Form | None, mode: str, p_right: float) -> dict[str, float | str]:
    if form is None:
        return {}
    c, kinds, every = form
    return {"p_corrected": round(c.predict(p_right, kinds.get(mode, []), every), 6), "correction": c.id}


def _form(db: Session, learner_id: str, at: datetime) -> Form | None:
    """The learner's form as it was at `at`. None with no correction, or one fitted since: a copy made again later must
    not be shown a forecast that could have learned from its answer."""
    c = correction.read(Path(settings.SETTINGS.home()))
    if c is None or c.at > at:
        return None
    kinds, every = correction.form(db, learner_id, at)
    return c, kinds, every


def mirror(
    c: Choice,
    session_id: str,
    seq: int,
    learner_id: str,
    at: datetime,
    snapshot: str | None,
    form: Form | None = None,
) -> recommend.Decision | None:
    """The shared record of an engine decision, or None for one that chose no round or was drawn by an earlier version's own code."""
    version = int(c.policy.rsplit("@", 1)[1])
    if c.action not in (Action.ROUND, Action.CHOICE) or version < ENGINE_FROM:
        return None
    policy = kept(c.policy)
    candidates = tuple(
        recommend.Considered(
            id=str(x.mode),
            set_aside=None if x.probability > 0 else (x.set_aside.value if x.set_aside is not None else "not drawn"),
            score=x.utility if x.probability > 0 else None,  # the shared engine scores only what was open
            accept=1.0,  # the app's own score is the whole of it: an activity as `decide` records one given only a utility
            fulfilment=1.0,
            desirability=None,
            cost=0.0,
            order=0.0,
            rest=False,
            features={
                "utility": x.utility,
                "p_right": x.p_right,
                "learning": x.learning,
                "action": x.action.value,
                "level": x.level,
                **_corrected(form, str(x.mode), x.p_right),
            },
            group=(
                x.group
                if x.group is not None
                else (_AREA_OF.get(Mode(x.mode), "general") if x.mode in _MODE_VALUES else "general")
            ),
            chance=x.probability if x.probability > 0 else None,
            exposure=None,
            own=True,
        )
        for x in c.candidates
    )
    if c.action is Action.CHOICE and c.offers:
        # The first offer is the draw; the second is put forward as the best of the rest, so it is certain once the first is known.
        offered = tuple(
            recommend.Offered(str(o.mode), i, c.probability if i == 0 else 1.0) for i, o in enumerate(c.offers)
        )
    else:
        offered = (recommend.Offered(str(c.mode) if c.mode else "", 0, c.probability),)
    d = recommend.Decision(
        id=f"{session_id}:{seq}",
        person=learner_id,
        surface=SURFACE,
        at=at.timestamp(),
        mode="single",
        presentation="assigned" if c.action is Action.ROUND else "chosen",
        method="rule",
        size=1,
        preset=recommend.Preset(c.policy, temperature=policy.tau, slice_share=policy.epsilon, shortlist=None),
        snapshot=snapshot,
        candidates=candidates,
        offered=offered,
        rest=(),
    )
    # Whether the draw was the softmax or the uniform share is not in Flashtap's own record, but the shared engine makes the same draw
    # from the same key (utility@53 on), so asking it says which: its answer is taken only when it picked what Flashtap did.
    again = recommend.replay(d)
    return replace(d, method=again.method) if again.offered[:1] == d.offered[:1] else d


def _log(db: Session) -> DecisionLog:
    """The log on the engine behind the session (a session may be bound to one connection; the log opens its own transactions)."""
    bind = db.get_bind()
    return DecisionLog(bind if isinstance(bind, Engine) else bind.engine, RECOMMEND)


def stamp(db: Session, policy: str, at: datetime) -> str | None:
    """The version of the day's snapshot (design/engine.md D24 in recommending-research), written the first time a decision of the day asks:
    for now only the policy version, as nothing is fitted in the shared engine, so every decision names the settings it was made under and a day
    is one unit to compare. A failure leaves the decision without a version."""
    version = f"flashtap-{at.date().isoformat()}"
    try:
        with suppress(
            IntegrityError
        ):  # a version is written once: a second try, in whatever order the day's decisions are copied, is this
            _log(db).save_snapshot(version, {"policy": policy, "fitted": False}, at=at.timestamp())
        return version
    except Exception:
        LOG.exception("Flashtap could not write the day's snapshot")
        return None


def engines(policy: str) -> bool:
    """Whether a decision was the engine's own. The picker's (`picker.py`) keep their log on the decision itself and
    have no copy here: the shared log's candidates and draw are not what chose them."""
    return policy.startswith("utility@")


form_at = _form  # the picker starts its chance from the same corrected number


def log_decision(
    db: Session, c: Choice, session_id: str, seq: int, learner_id: str, at: datetime, snapshot: str | None
) -> None:
    if not engines(c.policy):
        return
    try:
        try:
            form = _form(db, learner_id, at) if c.action in (Action.ROUND, Action.CHOICE) else None
        except Exception:
            LOG.exception("Flashtap could not correct the chances of decision %s:%s", session_id, seq)
            form = None
        d = mirror(c, session_id, seq, learner_id, at, snapshot or stamp(db, c.policy, at), form)
        if d is not None:
            _log(db).record(d)
    except Exception:
        LOG.exception("Flashtap could not copy decision %s:%s to the shared log", session_id, seq)


def copy(db: Session, row: Decision) -> None:
    """Copy a stored decision again: the first copy failed, or was never made (a record is idempotent, so a decision already there is left)."""
    log_decision(db, logged(row), row.session_id, row.seq, row.learner_id, utc(row.at), None)


def forget(db: Session, learner_id: str) -> None:
    """Delete everything the shared log holds about a learner, in the caller's own transaction: it commits or rolls back with the
    learner's own rows, so a deleted learner is gone from both or from neither."""
    d, e = RECOMMEND.decisions, RECOMMEND.events
    db.execute(delete(e).where(e.c.decision.in_(select(d.c.id).where(d.c.person == learner_id))))
    db.execute(delete(d).where(d.c.person == learner_id))


def _observe(db: Session, row: Decision, name: str, activity: str, value: float, key: str, at: datetime) -> None:
    """One event on a decision's copy, made first if it is not there yet; failures are logged and never raised."""
    decision = f"{row.session_id}:{row.seq}"
    if not engines(row.policy):
        return
    try:
        for attempt in range(2):
            try:
                _log(db).observe(decision, name, at=at.timestamp(), activity=activity, value=value, key=key)
                return
            except KeyError:
                if attempt:
                    LOG.warning("Flashtap decision %s has no copy in the shared log to attach %s to", decision, key)
                    return
                copy(
                    db, row
                )  # a copy that failed or was never made (decisions from before the copy was kept have none and stay without)
    except Exception:
        LOG.exception("Flashtap could not copy %s to the shared log", key)


def log_answer(db: Session, row: Decision, event_id: str, mode: str, first_correct: bool, at: datetime) -> None:
    """The answer to a decision: 1 for a right first answer, 0 for a wrong one. Keyed by the attempt, so a second call is a no-op."""
    _observe(db, row, "answered", mode, float(first_correct), f"attempt:{event_id}", at)


def log_pick(db: Session, row: Decision, offer: int, mode: str, at: datetime) -> None:
    """The learner's pick in a choice of two: the offer's number, on the activity picked."""
    _observe(db, row, "picked", mode, float(offer), f"pick:{row.session_id}:{row.seq}", at)


def log_strike(db: Session, row: Decision, event_id: str, mode: str, at: datetime) -> None:
    """A grown-up struck the attempt out: an `answered` event with the same attempt stays in the log (it is append-only), and this one
    cancels it. Whatever reads the log must leave out answers that have a `struck` event."""
    _observe(db, row, "struck", mode, 1.0, f"strike:{event_id}", at)
