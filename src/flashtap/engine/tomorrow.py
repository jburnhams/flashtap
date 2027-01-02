"""The rounds made for the next day, to skim, and a grown-up's "Not this" on one of them (learning-research
`design/flashtap-way-forward.md`, phase 3 steps 4 and 5). The page is there to look at and is no gate: nothing
waits for it. It names templates and kinds, never a learner: the same round made for two learners is one row.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import Field
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from strata_python.contracts import ApiModel, Task

from flashtap.engine import made, watch
from flashtap.learners.models import Decision, MadeRound, MadeSet

if TYPE_CHECKING:
    from strata_python.tasks.queue import Queue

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


class RebuildIn(ApiModel):
    """The night job by hand (the plan, night job step 12): `quick` makes again what no longer builds as it was made,
    for every kind or for the one named; `full` is the whole night job. The third size, withdraw, is "Not this"."""

    size: Literal["quick", "full"] = "quick"
    template: str | None = Field(default=None, max_length=300)  # a template id or a kind; a quick rebuild only


class RebuildOut(ApiModel):
    """The latest making of rounds, by the night or by hand: how far it is, and how it went."""

    id: int
    state: str  # as every job's (`contracts.Task`)
    at: datetime  # when it ended, or when it was asked for
    size: str | None = None  # known once it has ended
    learners: int = 0
    made: int = 0
    carried: int = 0
    dropped: int = 0
    failed: list[str] = Field(default_factory=list[str])  # why each set that was not made was not; names no learner


def rebuild(q: "Queue", body: RebuildIn) -> RebuildOut:
    """Queue a rebuild. Asked for twice while one like it waits or runs, it is the same one."""
    from flashtap import jobs  # here: it imports the learner records, which this package is part of

    if body.size == made.FULL and body.template is not None:
        raise ValueError("The whole night job is for every kind. Make one kind again with the quick size.")
    options: dict[str, Any] = {"size": body.size} | ({"templates": [body.template]} if body.template else {})
    job_id = q.enqueue(jobs.ROUNDS_MAKE, options, dedupe=True, resources=["rounds"], priority=jobs.ROUNDS_FIRST)
    job = q.get(job_id)
    assert job is not None  # noqa: S101 - just queued
    return _rebuilt(job.to_task())


def latest(q: "Queue") -> RebuildOut | None:
    """The newest run, or None before the first."""
    from flashtap import jobs

    newest = q.page(kind=jobs.ROUNDS_MAKE, limit=1).items
    return _rebuilt(newest[0]) if newest else None


def _rebuilt(task: Task) -> RebuildOut:
    told: dict[str, Any] = cast("dict[str, Any]", task.result or {})
    sets: Any = told.get("failed") or []
    why: list[str] = [made.told(str(x)) for x in sets]
    if task.error and not why:
        why = ["The job stopped before it ended. Some sets may have been made before it did."]
    return RebuildOut(
        id=int(task.id),
        state=task.state,
        at=task.finished_at or task.created_at,
        size=told.get("size"),
        **{k: int(told.get(k) or 0) for k in ("learners", "made", "carried", "dropped")},
        failed=why,
    )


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
