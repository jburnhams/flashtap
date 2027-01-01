"""Made rounds a review withdrew, to look at, and putting a good one back (the owner, 2027-01-01: "we can check them
next day and if ok then carry over to next day").

The round review withdraws a round it finds a major fault in (`engine/madereview.py`), and some of those are judgement
calls. A person who disagrees puts the round back. It is then `clean`, so it is not reviewed again and no longer keeps
its template out of the next night, and it waits in the learner's set in play, moved there if a newer set has been made
since. The findings stay on it, with when it was put back.

Only what a review withdrew is here. "Not this" and a pull are a person's or play's own decision, and a round that no
longer built could not be played anyway.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.orm import Session
from strata_python.contracts import ApiModel
from strata_python.db.writes import lock_row
from strata_python.templates.store import TemplateStore

from flashtap import settings
from flashtap.engine import made, madereview, marks, sessions, watch
from flashtap.learners import models
from flashtap.learners.models import MadeRound, utc
from flashtap.mechanics import Mode

# How long a withdrawn round is listed, and how long one put back is sure of a place in the next set: a weekend.
RECENT = timedelta(days=3)
PUT_BACK = "put_back"  # in `review_notes`: when a person put it back

Key = tuple[str, str | None, int, int | None, int, bool]


class FindingOut(ApiModel):
    severity: str
    title: str
    body: str


class WithdrawnRow(ApiModel):
    """One round a review withdrew. `made` is the id `restore` takes; the rest draws it again, as `tomorrow.MadeRow`."""

    made: str
    mode: str
    template_id: str | None
    version: int
    level: int | None
    seed: int
    area: str
    sets: int  # how many learners it was made for
    reviewed_at: datetime
    findings: list[FindingOut]  # what withdrew it first
    barred: str | None  # why it cannot be put back; None when it can


class PutBackIn(ApiModel):
    made: str


class PutBackOut(ApiModel):
    template_id: str | None
    mode: str
    restored: int  # sets it waits in again
    already: int  # sets that hold the same round already, so it is not put in twice


def _key(r: MadeRound) -> Key:
    # `watch` is part of it: whether a round can go back depends on it (`_bars`), so the answer for one holds for all.
    return (r.mode, r.template_id, r.version, r.level, r.seed, r.watch)


def _withdrawn(db: Session, now: datetime) -> list[MadeRound]:
    return list(
        db.scalars(
            select(MadeRound)
            .where(
                MadeRound.state == made.WITHDRAWN,
                MadeRound.review == madereview.MAJOR,
                MadeRound.reviewed_at >= now - RECENT,
                MadeRound.played_at.is_(None),
            )
            .order_by(MadeRound.reviewed_at.desc(), MadeRound.mode, MadeRound.level, MadeRound.seed, MadeRound.id)
        )
    )


def _bars(db: Session) -> Callable[[MadeRound], str | None]:
    """What says why a round could not be played if it were put back, or None. The same things play asks of a made
    round (`sessions._picked`), so nothing is put back only to be withdrawn again unseen."""
    from flashtap import rounds  # here: it reads every pack

    store_ = TemplateStore(sessions.engine_of(db), models.TEMPLATES)
    hold = marks.parse_hold(settings.made_hold())
    pulled = watch.pulled_at(db)

    def bar(r: MadeRound) -> str | None:
        tid = r.template_id or r.mode
        row = store_.get_template(tid)
        kept = store_.get_version(tid, row.latest_version) if row is not None else None
        if marks.held(hold, r.mode, r.template_id, kept.spec.generator.ref if kept is not None else None):
            return "Its kind is on the hold list."
        if row is not None and row.status == "retired":
            return "Its template has been retired."
        if row is not None and not r.watch and row.status != "live":
            return "Its template is not live now."  # only a round made on watch is played from a draft
        if "template_round" not in r.payload:
            # A built-in kind's round carries the kind's own version in the code.
            same = r.mode in {m.value for m in rounds.TEMPLATES} and rounds.TEMPLATES[Mode(r.mode)].version == r.version
            return None if same else "Its kind has changed since."
        if row is None:
            return "Its template is gone."
        if row.live_version is None and pulled.get(tid, 0) >= r.version:
            return "Its template was pulled."
        played = row.latest_version if row.live_version is None else row.live_version
        return None if played == r.version else "Its template has changed since."

    return bar


def withdrawn(db: Session, now: datetime) -> list[WithdrawnRow]:
    """The rounds a review withdrew in the last three days, the latest first. The same round made for two learners is
    one row, and no learner is named."""
    stored = made.template_versions(db)  # the page opens a round of a template at its stored version
    bar = _bars(db)
    out: dict[Key, WithdrawnRow] = {}
    for r in _withdrawn(db, now):
        if (key := _key(r)) in out:
            out[key].sets += 1
            continue
        assert r.reviewed_at is not None  # noqa: S101 - asked for by it
        notes: dict[str, Any] = r.review_notes or {}
        out[key] = WithdrawnRow(
            made=r.id,
            mode=r.mode,
            template_id=r.template_id,
            version=stored(r) or r.version,
            level=r.level,
            seed=r.seed,
            area=r.area,
            sets=1,
            reviewed_at=utc(r.reviewed_at),
            findings=[
                FindingOut(severity=f["severity"], title=f.get("title") or "", body=f.get("body") or "")
                for f in cast("list[dict[str, Any]]", notes.get("findings") or [])
            ],
            barred=bar(r),
        )
    return list(out.values())


def restore(db: Session, now: datetime, made_id: str) -> PutBackOut:
    """Put the round back for every learner it was made for. KeyError when it is not one a review withdrew lately
    (or someone has put it back since), ValueError when it could not be played."""
    rows = _withdrawn(db, now)
    one = next((r for r in rows if r.id == made_id), None)
    if one is None:
        raise KeyError("That round is not one a review withdrew in the last three days, or it is back already.")
    if (why := _bars(db)(one)) is not None:
        raise ValueError(f"That round cannot be put back. {why}")
    out = PutBackOut(template_id=one.template_id, mode=one.mode, restored=0, already=0)
    row = TemplateStore(sessions.engine_of(db), models.TEMPLATES).get_template(one.template_id or one.mode)
    live = row is not None and row.live_version is not None
    # By learner, so two people putting rounds back take the locks in one order.
    for r in sorted((x for x in rows if _key(x) == _key(one)), key=lambda x: x.learner_id):
        # The night takes this lock to put its set in play (`made.make`): the set read here stays the one in play until
        # this is committed.
        lock_row(db, models.Learner, r.learner_id)
        db.expire_all()
        cur = made.current(db, r.learner_id)
        assert cur is not None  # noqa: S101 - the round's own set was a good one
        # The night has run since: the set in play is a newer one, and may have been given the same round.
        same = [
            x
            for x in made.rounds_of(db, cur.id)
            if x.id != r.id and x.mode == r.mode and x.payload == r.payload and x.state != made.WITHDRAWN
        ]
        back = {PUT_BACK: now.isoformat()}
        # A copy of one the set holds already stays out, as the round waits there. It is marked clean all the same: left
        # `major` it would stay on the list for good and keep its template out of the next night.
        values: dict[str, Any] = {"review": madereview.CLEAN, "review_notes": {**(r.review_notes or {}), **back}}
        if not same:
            # Made on watch and made live since: an ordinary round now.
            values |= {"state": made.UNPLAYED, "set_id": cur.id, "watch": r.watch and not live}
        took = db.execute(
            update(MadeRound)
            # put back once, should two people press at the same time
            .where(MadeRound.id == r.id, MadeRound.state == made.WITHDRAWN, MadeRound.review == madereview.MAJOR)
            .values(**values)
            .execution_options(synchronize_session=False)
        )
        if not cast("CursorResult[Any]", took).rowcount:
            continue
        out.already += bool(same)
        out.restored += not same
        for x in same:
            if x.state == made.UNPLAYED:  # the one that will be played is the one judged fine
                x.review, x.review_notes = madereview.CLEAN, {**(x.review_notes or {}), **back}
        db.flush()
    db.commit()
    db.expire_all()
    return out


def stays(r: MadeRound, now: datetime) -> bool:
    """Whether a person put this unplayed round back lately: the night and a quick rebuild then keep it though they
    have no place for it (its template may still sit out for another of its rounds). After three days it is a round
    like any other."""
    at = (r.review_notes or {}).get(PUT_BACK)
    return at is not None and now - utc(datetime.fromisoformat(at)) <= RECENT
