"""What play decides about a template on watch (learning-research `design/flashtap-way-forward.md`, phase 3 steps 2
and 3 and its check): it is made live, or pulled back to draft, by its first answers. No one approves either.

- **Counted**: the first answer to the first showing of a made round that was on watch, at the template's latest
  version, from any learner. A rushed answer, an answer struck by a grown-up and an answer to a round shown before
  (`picker.first_showings`) are left out: none of them says how good the round is.
- **Live**: `LIVE_ANSWERS` counted answers and a share right clearly above chance for the tiles the rounds offered
  (`clearly_above`: fewer than `ALPHA` of runs of pure guessing would do as well). It must still pass the checks a
  grown-up's publish does; a template that does not is pulled, with that as the reason.
- **Pulled**: `PULL_ANSWERS` counted answers and a share right no better than chance, or a grown-up's "Not this". It
  goes back to draft, its unplayed rounds are withdrawn, and it is not ready again (`pulled_at`) until a later
  version has a clean review.
- **Three weeks**: from the night a template first entered a set (`entered`, kept by the night job). One that gets
  there with too few answers is not pulled: the limit of three rounds a night is lifted for it (`overdue`, read by
  `made.make`) and the weekly report names it.

Every step is a row of `watch_events`, with the counts it was decided on, so the report and whoever repairs a pulled
template can read why. `settle` is run by the night job before it makes the sets.
"""

import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import comb
from typing import Any, cast

from sqlalchemy import CursorResult, Engine, select, update
from sqlalchemy.orm import Session
from strata_python.templates.store import TemplateStore

from flashtap import voice
from flashtap.engine import marks
from flashtap.learners import models, taps
from flashtap.learners.models import Attempt, Decision, MadeRound, Tombstone, WatchEvent, utc

log_ = logging.getLogger(__name__)

ENTERED, LIVE, PULLED, NOT_THIS = "entered", "live", "pulled", "not_this"
LIVE_ANSWERS = 15  # counted answers before a template can be made live
PULL_ANSWERS = 6  # and before it can be pulled for doing no better than chance
ALPHA = 0.05  # "clearly above chance": guessing alone does this well less often than one time in twenty
# A board with no tiles to tap (a word typed, pieces placed) cannot be guessed at one in N. It is held to this
# instead, so that one right answer in fifteen does not make it live. A guess: no such template has been on watch.
OPEN_CHANCE = 0.2
LIMIT = timedelta(weeks=3)
AT_CHANCE, NOT_VERIFIED, BY_A_GROWN_UP = "no_better_than_chance", "publish_verification_failed", "not_this"


@dataclass(frozen=True)
class Standing:
    """A template's counted answers on watch at one version."""

    template_id: str
    version: int
    answers: int = 0
    right: int = 0
    chance: float = 0.0  # the mean chance of a lucky first tap over the counted answers
    left_out: int = 0  # rushed, struck or to a round shown before

    def counts(self) -> dict[str, Any]:
        return {
            "answers": self.answers,
            "right": self.right,
            "chance": round(self.chance, 3),
            "left_out": self.left_out,
        }


def clearly_above(right: int, n: int, chance: float) -> bool:
    """Whether `right` of `n` is more than guessing at `chance` would give but one time in twenty: the upper tail of
    the binomial. The tile counts of the rounds differ a little, so `chance` is their mean, which is near enough."""
    if n <= 0:
        return False
    p = min(max(chance, 0.0), 1.0)
    return sum(comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(right, n + 1)) < ALPHA


def verdict(s: Standing) -> str | None:
    """`LIVE`, `PULLED` or None (still on watch) for a standing."""
    if s.answers >= PULL_ANSWERS and s.right <= s.chance * s.answers:
        return PULLED
    if s.answers >= LIVE_ANSWERS and clearly_above(s.right, s.answers, s.chance):
        return LIVE
    return None


def _chance(options: int) -> float:
    return 1 / options if options >= 2 else OPEN_CHANCE


def standings(db: Session, versions: Mapping[str, int]) -> dict[str, Standing]:
    """The standing of each template in `versions` (template -> the version on watch)."""
    if not versions:
        return {}
    rounds = {
        r.id: r.template_id
        for r in db.scalars(select(MadeRound).where(MadeRound.watch, MadeRound.template_id.in_(sorted(versions))))
        if r.template_id is not None and r.version == versions[r.template_id]
    }
    tally: dict[str, list[float]] = {t: [0, 0, 0.0, 0] for t in versions}  # answers, right, chance summed, left out
    if rounds:
        kept = Decision.picker
        shown: dict[str, tuple[str, bool]] = {}  # decision -> (template, whether it was the round's first showing)
        for id_, made_id, again, back, unseen in db.execute(
            select(
                Decision.id,
                kept["made"].as_string(),
                kept["again"].as_boolean(),
                kept["back"].as_boolean(),
                kept["unseen"].as_boolean(),
            ).where(Decision.policy.like("picker@%"), Decision.picker.is_not(None))
        ):
            if made_id in rounds and not unseen:
                shown[id_] = (rounds[made_id], not (again or back))
        struck = set(db.scalars(select(Tombstone.event_id)))
        for a in db.scalars(select(Attempt).where(Attempt.decision_id.in_(sorted(shown)))):
            tid, first = shown[a.decision_id or ""]
            t = tally[tid]
            rushed = taps.rushed(taps.read(a.taps), a.first_correct)
            if not first or rushed or a.event_id in struck or a.outcome == "left":
                t[3] += 1
                continue
            t[0] += 1
            t[1] += a.first_correct
            t[2] += _chance(a.options)
    return {
        tid: Standing(tid, versions[tid], int(n), int(right), chance / n if n else 0.0, int(out))
        for tid, (n, right, chance, out) in tally.items()
    }


# The record.


def _note(
    db: Session,
    template_id: str,
    version: int,
    event: str,
    now: datetime,
    *,
    reason: str | None = None,
    note: str | None = None,
    counts: Mapping[str, Any] | None = None,
) -> None:
    db.add(
        WatchEvent(
            id=uuid.uuid4().hex,
            template_id=template_id,
            version=version,
            event=event,
            at=now,
            reason=reason,
            note=note,
            counts=dict(counts) if counts is not None else None,
        )
    )


def events(db: Session, since: datetime | None = None, until: datetime | None = None) -> list[WatchEvent]:
    """The record, oldest first."""
    q = select(WatchEvent).order_by(WatchEvent.at, WatchEvent.id)
    if since is not None:
        q = q.where(WatchEvent.at >= since)
    if until is not None:
        q = q.where(WatchEvent.at < until)
    return list(db.scalars(q))


def pulled_at(db: Session) -> dict[str, int]:
    """Each pulled template and the latest version it was pulled at. It is not ready again until a later version has
    a clean review (`made.watching`)."""
    out: dict[str, int] = {}
    for tid, version in db.execute(
        select(WatchEvent.template_id, WatchEvent.version).where(WatchEvent.event == PULLED)
    ):
        out[tid] = max(out.get(tid, version), version)
    return out


def entered(db: Session) -> dict[tuple[str, int], datetime]:
    """When each template's version first entered a set."""
    return {
        (tid, version): utc(at)
        for tid, version, at in db.execute(
            select(WatchEvent.template_id, WatchEvent.version, WatchEvent.at)
            .where(WatchEvent.event == ENTERED)
            .order_by(WatchEvent.at.desc())
        )
    }


def note_entered(db: Session, now: datetime) -> list[str]:
    """Record the templates that are in a set on watch for the first time. Run by the night job once the sets are
    made, so the three weeks run from that night."""
    known = entered(db)
    fresh = sorted(
        {
            (tid, version)
            for tid, version in db.execute(
                select(MadeRound.template_id, MadeRound.version).where(MadeRound.watch, MadeRound.state == "unplayed")
            )
            if tid is not None and (tid, version) not in known
        }
    )
    for tid, version in fresh:
        _note(db, tid, version, ENTERED, now)
    db.commit()
    return [tid for tid, _ in fresh]


def _settled(db: Session) -> set[tuple[str, int]]:
    return {
        (tid, version)
        for tid, version in db.execute(
            select(WatchEvent.template_id, WatchEvent.version).where(WatchEvent.event.in_((LIVE, PULLED)))
        )
    }


def overdue(db: Session, now: datetime) -> dict[str, datetime]:
    """The templates on watch for more than three weeks with nothing decided, and when each entered."""
    done = _settled(db)
    return {tid: at for (tid, version), at in entered(db).items() if (tid, version) not in done and now - at > LIMIT}


# What is done about it.


def withdraw(db: Session, template_id: str) -> int:
    """Take a template's unplayed rounds out of every learner's set. They keep their rows, which the log points to."""
    done = db.execute(
        update(MadeRound)
        .where(MadeRound.template_id == template_id, MadeRound.state == "unplayed")
        .values(state="withdrawn")
    )
    return int(cast("CursorResult[Any]", done).rowcount or 0)


def pull(
    engine: Engine,
    db: Session,
    template_id: str,
    now: datetime,
    *,
    reason: str,
    note: str | None = None,
    counts: Mapping[str, Any] | None = None,
) -> bool:
    """Pull a template that has never been live back to draft, with the reason kept, and withdraw its unplayed
    rounds. False when it is not such a template (live, retired or unknown): nothing is changed."""
    store = TemplateStore(engine, models.TEMPLATES)
    row = store.get_template(template_id)
    if row is None or row.status not in marks.NEVER_LIVE or row.live_version is not None:
        return False
    if row.status != "draft":
        # Raises ValueError when it changed meanwhile: whoever changed it decides, and tomorrow night looks again.
        store.set_status(template_id, "draft", note=f"pulled from watch ({reason})")
    _note(db, template_id, row.latest_version, PULLED, now, reason=reason, note=note, counts=counts)
    withdraw(db, template_id)
    db.commit()
    log_.warning("pulled from watch: template=%s version=%d reason=%s", template_id, row.latest_version, reason)
    return True


def _go_live(engine: Engine, db: Session, s: Standing, now: datetime, voice_store: voice.Store | None) -> str:
    """Make a template live as a grown-up's publish would, by the same checks. Returns what happened, `LIVE` or
    `PULLED`."""
    from flashtap.templates import api as templates_api

    store = TemplateStore(engine, models.TEMPLATES)
    report = templates_api.verify_version(engine, s.template_id, s.version, mode="publish", voice_store=voice_store)
    if report is None or not report.ok:
        pull(engine, db, s.template_id, now, reason=NOT_VERIFIED, counts=s.counts())
        return PULLED
    version = store.get_version(s.template_id, s.version)
    summary = {**((version.review_summary if version is not None else None) or {}), **templates_api.summary_of(report)}
    # No built-in kind is ever on watch (`made.watching`), so there is no kind status to keep in step.
    store.publish(
        s.template_id, s.version, review_summary=summary, note=f"made live by play ({s.right} of {s.answers} right)"
    )
    # Its rounds already made stay in the sets: they are the live version now, and the mark goes at the next night.
    _note(db, s.template_id, s.version, LIVE, now, counts=s.counts())
    db.commit()
    log_.info("made live by play: template=%s version=%d %s", s.template_id, s.version, s.counts())
    return LIVE


def on_watch(db: Session, engine: Engine) -> dict[str, int]:
    """The templates on watch now and the version each is at: entered, never live, and nothing decided."""
    store = TemplateStore(engine, models.TEMPLATES)
    done = _settled(db)
    out: dict[str, int] = {}
    for tid, version in entered(db):
        row = store.get_template(tid)
        if (
            row is not None
            and (tid, version) not in done
            and row.status in marks.NEVER_LIVE
            and row.live_version is None
            and row.latest_version == version
        ):
            out[tid] = version
    return out


def settle(
    engine: Engine, db: Session, now: datetime, *, voice_store: voice.Store | None = None
) -> dict[str, list[str]]:
    """Make live or pull every template on watch whose answers say so. One template's failure does not stop the
    rest: it stays on watch and tomorrow night looks again."""
    out: dict[str, list[str]] = {LIVE: [], PULLED: []}
    for tid, s in sorted(standings(db, on_watch(db, engine)).items()):
        what = verdict(s)
        try:
            if what == PULLED:
                what = PULLED if pull(engine, db, tid, now, reason=AT_CHANCE, counts=s.counts()) else None
            elif what == LIVE:
                what = _go_live(engine, db, s, now, voice_store)
        except Exception:
            db.rollback()
            log_.exception("a template on watch could not be settled: %s", tid)
            continue
        if what is not None:
            out[what].append(tid)
    return out


def not_this(
    engine: Engine, db: Session, template_id: str, now: datetime, *, note: str | None = None
) -> dict[str, Any]:
    """A grown-up's "Not this": the template's unplayed rounds leave every set at once, and one on watch is pulled.
    A live template stays live (taking it down is the Templates page's job); the use is logged either way."""
    store = TemplateStore(engine, models.TEMPLATES)
    row = store.get_template(template_id)
    if row is None:
        raise KeyError(f"There is no template {template_id!r}.")
    was_pulled = pull(engine, db, template_id, now, reason=BY_A_GROWN_UP, note=note)
    withdrawn = 0 if was_pulled else withdraw(db, template_id)
    _note(db, template_id, row.latest_version, NOT_THIS, now, note=note, counts={"pulled": was_pulled})
    db.commit()
    return {"template_id": template_id, "pulled": was_pulled, "withdrawn": withdrawn}


def rows(db: Session, engine: Engine, now: datetime) -> Sequence[tuple[Standing, datetime | None, bool]]:
    """Each template on watch with its standing, when it entered and whether it is past the three weeks."""
    versions = on_watch(db, engine)
    since, late = entered(db), overdue(db, now)
    return [(s, since.get((tid, s.version)), tid in late) for tid, s in sorted(standings(db, versions).items())]
