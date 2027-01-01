"""The rounds made for the next day, to skim, and a grown-up's "Not this" on one of them (learning-research
`design/flashtap-way-forward.md`, phase 3 steps 4 and 5). The page is there to look at and is no gate: nothing
waits for it. It names templates and kinds, never a learner: the same round made for two learners is one row.
"""

from datetime import datetime
from typing import Any

from pydantic import Field
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from strata_python.contracts import ApiModel

from flashtap.engine import made, watch
from flashtap.learners.models import Decision, MadeRound, MadeSet

NOTE_CHARS = watch.NOTE_MAX  # what `watch_events.note` holds


class MadeRow(ApiModel):
    """One round waiting in a set. `made` is the id "Not this" takes; the rest is what draws the round again
    (`/review/round`), where it can be played with nothing recorded."""

    made: str
    mode: str
    template_id: str | None
    version: int
    level: int | None
    seed: int
    area: str
    watch: bool
    negative: bool
    review: str | None
    sets: int  # how many learners' sets hold it
    new_since: datetime | None  # when its template first went on watch; None for one that was live before


class NotThisIn(ApiModel):
    """Which round: by its made id, or by the decision that showed it (what the play screen knows)."""

    made: str | None = None
    decision: str | None = None
    note: str = Field(default="", max_length=NOTE_CHARS)


class NotThisOut(ApiModel):
    template_id: str | None
    mode: str
    pulled: bool  # it was on watch, and is back to draft
    withdrawn: int  # rounds taken out of the sets
    version: int | None = None  # the version pulled, when one was


def rows(db: Session) -> list[MadeRow]:
    """Every unplayed round of every learner's set in play, newest templates first."""
    current = [
        s.id for s in (made.current(db, lid) for lid in sorted(set(db.scalars(select(MadeSet.learner_id))))) if s
    ]
    since = {tid: at for (tid, _), at in sorted(watch.entered(db).items(), key=lambda kv: kv[1])}
    stored = made.template_versions(db)  # the page opens a round of a template at its stored version
    out: dict[tuple[Any, ...], MadeRow] = {}
    for r in db.scalars(
        select(MadeRound).where(MadeRound.set_id.in_(current), MadeRound.state == made.UNPLAYED).order_by(MadeRound.id)
    ):
        key = (r.mode, r.template_id, r.version, r.level, r.seed)
        if key in out:
            out[key].sets += 1
            continue
        out[key] = MadeRow(
            made=r.id,
            mode=r.mode,
            template_id=r.template_id,
            version=stored(r) or r.version,
            level=r.level,
            seed=r.seed,
            area=r.area,
            watch=r.watch,
            negative=r.negative,
            review=r.review,
            sets=1,
            new_since=since.get(r.template_id or ""),
        )
    return sorted(
        out.values(),
        key=lambda x: (
            x.new_since is None,
            -x.new_since.timestamp() if x.new_since else 0.0,
            x.mode,
            x.level or 0,
            x.seed,
        ),
    )


def not_this(engine: Engine, db: Session, body: NotThisIn, now: datetime) -> NotThisOut:
    """Withdraw the round named and every unplayed round of its template or kind, and pull a template on watch
    (`watch.not_this`). KeyError when the round is not one that was made."""
    made_id = body.made
    if made_id is None and body.decision is not None:
        kept = db.get(Decision, body.decision)
        logged = kept.picker if kept is not None else None
        made_id = str(logged["made"]) if logged and logged.get("made") else None
    row = db.get(MadeRound, made_id) if made_id else None
    if row is None:
        raise KeyError("That round is not one made ahead, so there is nothing to withdraw.")
    note = body.note.strip() or None
    # At the round's own version: refusing a round of an earlier version pulls no later one that is on watch now.
    version = row.version if row.template_id is not None else None
    done = watch.not_this(engine, db, row.template_id, now, note=note, mode=row.mode, version=version)
    return NotThisOut(
        template_id=row.template_id,
        mode=row.mode,
        pulled=done["pulled"],
        withdrawn=done["withdrawn"],
        version=done["version"],
    )
