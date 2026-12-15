"""Each engine decision, and what became of it, written to the shared recommender's log too (`strata_python.recommend`).

Flashtap keeps its own decision log (`decisions`: the engine's candidates with all their terms, choices of two, the learner's pick,
and a replay across every policy version) and that stays what a replay reads. This is a second copy in the shared log's shape, so the
tools built on that log (offline comparison of policies, the chance of every candidate, pruning and forgetting a person) work on
Flashtap's data as they do on another app's, and so a change to the shared engine can be checked against what Flashtap did.

What is written: a round (or a choice of two) of an engine session made by the shared engine's draw (utility@53 on), as one decision whose
id is `<session>:<seq>`, with every candidate (its utility as its own score, its area as its group, its chance) and an `answered` event
when the round is answered (the attempt's id as the key, 1 for a right first answer, 0 for a wrong one). Breaks and ends choose nothing
and are not written. A failure here is logged and never reaches the learner: the shared copy is a copy.
"""

import logging
from dataclasses import replace
from datetime import datetime

from sqlalchemy import Engine
from sqlalchemy.orm import Session
from strata_python import recommend
from strata_python.recommend.store import DecisionLog

from flashtap.engine.policy import _AREA_OF, ENGINE_FROM, Action, Choice, kept  # pyright: ignore[reportPrivateUsage]
from flashtap.learners.models import RECOMMEND

LOG = logging.getLogger(__name__)
SURFACE = "flashtap:next"


def mirror(
    c: Choice, session_id: str, seq: int, learner_id: str, at: datetime, snapshot: str | None
) -> recommend.Decision | None:
    """The shared record of an engine decision, or None for one that chose no round or was drawn by an earlier version's own code."""
    version = int(c.policy.rsplit("@", 1)[1])
    if c.action not in (Action.ROUND, Action.CHOICE) or version < ENGINE_FROM:
        return None
    policy = kept(c.policy)
    candidates = tuple(
        recommend.Considered(
            id=x.mode.value,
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
            },
            group=_AREA_OF[x.mode],
            chance=x.probability if x.probability > 0 else None,
            exposure=None,
            own=True,
        )
        for x in c.candidates
    )
    if c.action is Action.CHOICE and c.offers:
        # The first offer is the draw; the second is put forward as the best of the rest, so it is certain once the first is known.
        offered = tuple(
            recommend.Offered(o.mode.value, i, c.probability if i == 0 else 1.0) for i, o in enumerate(c.offers)
        )
    else:
        offered = (recommend.Offered(c.mode.value if c.mode else "", 0, c.probability),)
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


def log_decision(
    db: Session, c: Choice, session_id: str, seq: int, learner_id: str, at: datetime, snapshot: str | None
) -> None:
    try:
        d = mirror(c, session_id, seq, learner_id, at, snapshot)
        if d is not None:
            _log(db).record(d)
    except Exception:
        LOG.exception("Flashtap could not copy decision %s:%s to the shared log", session_id, seq)


def forget(db: Session, learner_id: str) -> int:
    """Delete everything the shared log holds about a learner (a deleted learner is gone from it too); how many decisions went."""
    return _log(db).forget(learner_id)


def log_answer(
    db: Session, session_id: str, seq: int, mode: str, event_id: str, first_correct: bool, at: datetime
) -> None:
    try:
        _log(db).observe(
            f"{session_id}:{seq}",
            "answered",
            at=at.timestamp(),
            activity=mode,
            value=float(first_correct),
            key=f"attempt:{event_id}",
        )
    except KeyError:
        pass  # a decision made before the copy was kept, or by an earlier version: nothing to attach it to
    except Exception:
        LOG.exception("Flashtap could not copy answer %s to the shared log", event_id)
