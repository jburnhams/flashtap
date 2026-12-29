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
from flashtap.mechanics import Mode, SkillRole
from flashtap.templates import tap_only

Status = Literal["draft", "live"]
SEED_RIGHT = 5  # the migration and `kinds seed`: a kind a learner has answered right this many times starts live


class KindStatus(BaseModel):
    mode: Mode
    name: str
    status: Status
    note: str
    right: int  # right answers on this kind, all learners
    played: int  # rounds of it played, all learners, struck ones left out
    steps: int  # steps of difficulty it has
    mechanic: str


class KindStep(BaseModel):
    """One step of difficulty: what the template says of it, and how it has gone."""

    level: int
    says: str
    choices: int
    top: int | None
    exposure_ms: int | None
    peeks: int
    cue: int | None
    heard: bool
    unaided: bool
    played: int
    first_right: int  # first answer right
    right: int  # ended right (any try)
    missed: int
    left: int  # moved on unanswered
    mean_tries: float | None


class KindDetail(BaseModel):
    """Everything known about one kind, for the grown-up reviewing it before it goes live."""

    mode: Mode
    name: str
    description: str
    status: Status
    note: str
    changed_at: datetime | None
    mechanic: str
    version: int
    skills: list[SkillRole]
    held_out: bool
    most_choices: int
    read_aloud: bool
    hover: bool
    has_cue: bool
    steps: list[KindStep]
    played: int
    learners: int
    first_played: datetime | None
    last_played: datetime | None
    by_hand: int  # rounds a grown-up chose the kind for (Play's list, or Mixed)
    by_engine: int  # rounds that answered an engine decision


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


def _played(db: Session) -> dict[str, int]:
    q = (
        select(Attempt.mode, func.count())
        .outerjoin(Tombstone, Tombstone.event_id == Attempt.event_id)
        .where(Tombstone.event_id.is_(None))
        .group_by(Attempt.mode)
    )
    return dict(db.execute(q).tuples().all())


def statuses(db: Session) -> list[KindStatus]:
    have = {r.mode: r for r in db.scalars(select(RoundStatus))}
    rights = _rights(db)
    played = _played(db)
    decided = bool(have)
    out: list[KindStatus] = []
    for mode, t in rounds.TEMPLATES.items():
        row = have.get(mode.value)
        status: Status = "live" if not decided else ("live" if row is not None and row.status == "live" else "draft")
        out.append(
            KindStatus(
                mode=mode,
                name=t.name,
                status=status,
                note=row.note if row else "",
                right=rights.get(mode.value, 0),
                played=played.get(mode.value, 0),
                steps=len(t.levels),
                mechanic=t.mechanic.value,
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
    if status == "live" and (timed := sorted(m.value for m in modes if m.value in tap_only.KINDS)):
        raise ValueError(f"{tap_only.RULE}: {', '.join(timed)} cannot be put live.")
    if status == "draft" and not _stays_live(db, modes):
        raise ValueError("At least one kind must stay live: a learner would have nothing to play.")
    if not db.scalar(select(RoundStatus.mode).limit(1)):
        for m in rounds.TEMPLATES:
            db.add(
                RoundStatus(
                    mode=m.value, status="draft" if m.value in tap_only.KINDS else "live", note="", changed_at=when
                )
            )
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
        paused = m.value.startswith(("story_", "lesson_")) or m.value in tap_only.KINDS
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


def detail(db: Session, mode: Mode) -> KindDetail:
    """One kind as the review screen shows it. Raises ValueError for a kind that is not a template (Mixed)."""
    t = rounds.TEMPLATES.get(mode)
    if t is None:
        raise ValueError(f"{mode.value} is not a kind of round with a review of its own")
    status = next(x for x in statuses(db) if x.mode is mode)
    row = db.get(RoundStatus, mode.value)
    base = (
        select(Attempt)
        .outerjoin(Tombstone, Tombstone.event_id == Attempt.event_id)
        .where(Attempt.mode == mode.value, Tombstone.event_id.is_(None))
    )
    attempts = list(db.scalars(base))
    steps: list[KindStep] = []
    for i, lv in enumerate(t.levels):
        at = [a for a in attempts if a.level == i]
        steps.append(
            KindStep(
                level=i,
                says=lv.says,
                choices=lv.choices,
                top=lv.top,
                exposure_ms=lv.exposure_ms,
                peeks=lv.peeks,
                cue=lv.cue,
                heard=lv.heard,
                unaided=lv.unaided,
                played=len(at),
                first_right=sum(a.first_correct for a in at),
                right=sum(a.outcome == "right" for a in at),
                missed=sum(a.outcome == "missed" for a in at),
                left=sum(a.outcome == "left" for a in at),
                mean_tries=round(sum(a.tries for a in at) / len(at), 2) if at else None,
            )
        )
    times = [a.presented_at for a in attempts]
    return KindDetail(
        mode=mode,
        name=t.name,
        description=t.description,
        status=status.status,
        note=status.note,
        changed_at=row.changed_at if row else None,
        mechanic=t.mechanic.value,
        version=t.version,
        skills=[SkillRole(skill=s, role=r) for s, r in t.skills],
        held_out=t.held_out,
        most_choices=t.most,
        read_aloud=t.read_aloud,
        hover=t.hover,
        has_cue=t.cue is not None,
        steps=steps,
        played=len(attempts),
        learners=len({a.learner_id for a in attempts}),
        first_played=min(times) if times else None,
        last_played=max(times) if times else None,
        by_hand=sum(a.asked in (mode.value, "mixed") for a in attempts),
        by_engine=sum(a.decision_id is not None for a in attempts),
    )
