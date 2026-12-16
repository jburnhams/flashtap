"""Draft and live for each kind of round (the owner, 2026-12-15: "only put live new round kinds once reviewed").

A draft kind can be built and played by hand but the engine never chooses it for a learner; a live one can be chosen.
The table is `round_status`. A kind with no row is a draft as soon as the table has any row (so a kind added later waits
to be published); a table with no rows means nothing has been decided, and every kind is live, as on a fresh install.
`live_modes` is what a session snapshots (`Config.live`).
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from flashtap import rounds
from flashtap.learners.models import Attempt, RoundStatus, Tombstone
from flashtap.mechanics import Mode

Status = Literal["draft", "live"]
SEED_RIGHT = 5  # the migration and `kinds seed`: a kind a learner has answered right this many times starts live


class KindStatus(BaseModel):
    mode: Mode
    name: str
    status: Status
    note: str
    right: int  # right answers on this kind, all learners


class StatusIn(BaseModel):
    modes: list[Mode]
    status: Status
    note: str = ""


def live_modes(db: Session) -> list[str] | None:
    """The kinds the engine may choose, or None when nothing has been decided yet (every kind)."""
    rows = db.execute(select(RoundStatus.mode, RoundStatus.status)).all()
    return None if not rows else sorted(m for m, s in rows if s == "live")


def _rights(db: Session) -> dict[str, int]:
    # Not the attempts a grown-up struck out ("someone else was playing"), as every other tally skips them.
    q = (
        select(Attempt.mode, func.count())
        .outerjoin(Tombstone, Tombstone.event_id == Attempt.event_id)
        .where(Attempt.outcome == "right", Tombstone.event_id.is_(None))
        .group_by(Attempt.mode)
    )
    return dict(db.execute(q).tuples().all())


def statuses(db: Session) -> list[KindStatus]:
    have = {r.mode: r for r in db.scalars(select(RoundStatus))}
    rights = _rights(db)
    decided = bool(have)
    out: list[KindStatus] = []
    for mode, t in rounds.TEMPLATES.items():
        row = have.get(mode.value)
        status: Status = "live" if not decided else ("live" if row is not None and row.status == "live" else "draft")
        out.append(
            KindStatus(
                mode=mode, name=t.name, status=status, note=row.note if row else "", right=rights.get(mode.value, 0)
            )
        )
    return out


def _stays_live(db: Session, drafting: list[Mode]) -> bool:
    live = {x.mode for x in statuses(db) if x.status == "live"}
    return bool(live - set(drafting))


def set_status(db: Session, modes: list[Mode], status: Status, note: str = "", at: datetime | None = None) -> int:
    """Set these kinds to `status`. The first call on an install with nothing decided first settles every other kind as
    it is now (live), so one kind drafted does not make all the others drafts."""
    when = at or datetime.now(UTC)
    if status == "draft" and not _stays_live(db, modes):
        raise ValueError("At least one kind must stay live: a learner would have nothing to play.")
    if not db.scalar(select(RoundStatus.mode).limit(1)):
        for m in rounds.TEMPLATES:
            db.add(RoundStatus(mode=m.value, status="live", note="", changed_at=when))
        db.flush()
    for m in modes:
        row = db.get(RoundStatus, m.value)
        if row is None:
            db.add(RoundStatus(mode=m.value, status=status, note=note, changed_at=when))
        else:
            row.status, row.note, row.changed_at = status, note, when
    db.commit()
    return len(modes)


def seed(db: Session, minimum: int = SEED_RIGHT, note: str = "") -> tuple[int, int]:
    """Replace every row: a kind with `minimum` right answers or more is live, every other kind a draft. Returns (live, draft).
    The story and lesson kinds stay drafts whatever they have been answered (the owner paused them, 2026-12-15)."""
    rights = _rights(db)
    when = datetime.now(UTC)
    db.execute(delete(RoundStatus))
    live = 0
    for m in rounds.TEMPLATES:
        paused = m.value.startswith(("story_", "lesson_"))
        up = rights.get(m.value, 0) >= minimum and not paused
        live += up
        db.add(
            RoundStatus(
                mode=m.value,
                status="live" if up else "draft",
                note=note or (f"{minimum} or more right answers" if up else "not yet reviewed"),
                changed_at=when,
            )
        )
    if not live:
        db.rollback()
        raise ValueError(f"No kind has {minimum} right answers: seeding would leave nothing live.")
    db.commit()
    return live, len(rounds.TEMPLATES) - live
